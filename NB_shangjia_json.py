import time
import json
import re
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from tqdm import tqdm
from googletrans import Translator  # 请安装 googletrans==4.0.0-rc1

# 全局翻译缓存
translation_cache = {}
translator = Translator()

def translate_text(text, target="zh-cn"):
    if text in translation_cache:
        return translation_cache[text]
    try:
        translated = translator.translate(text, dest=target).text
        translation_cache[text] = translated
        return translated
    except Exception as e:
        return text

# 预编译正则表达式
shipping_address_pattern = re.compile(r'"(\d{3,5},[^"]+)",\s*"(\d{5})"')
product_spec_pattern = re.compile(r"DOCUMENTS(.*?)About us", re.DOTALL | re.IGNORECASE)
product_code_pattern = re.compile(r"Product Code:\s*([^\s]+)")
shipping_fee_pattern = re.compile(r"Est\. shipping fee\s*\$([\d\.]+)")

def extract_shipping_address_from_text(page_source):
    """
    尝试从页面源码中提取原始发货地址文本，
    先用固定正则匹配（格式为 "地址部分", "邮政编码"），
    如未匹配则尝试宽松匹配包含5位数字的地址。
    """
    match = shipping_address_pattern.search(page_source)
    if match:
        raw_address = f"{match.group(1)}, {match.group(2)}"
        return raw_address
    match = re.search(r'(\d+\s+[\w\s\.,-]+?\d{5}[\w\s\.,-]*)', page_source)
    if match:
        return match.group(1)
    return ""

def parse_shipping_address(address_str):
    """
    根据地址字符串解析发货地址，返回字典格式：
      {
          "发货人姓名": ...,
          "国家": ...,
          "州/省": ...,
          "城市": ...,
          "街道地址": ...,
          "邮政编码": ...
      }
    说明：
      - 此处假定地址中不包含发货人姓名（默认 "NONE"），
      - 默认国家为 US，
      - 先对地址归一化，再用逗号拆分判断各字段。
    """
    addr = address_str.lower().strip()
    addr = re.sub(r'\s+', ' ', addr)
    addr = addr.replace('.', ',')

    postal_code_match = re.search(r'\b\d{5}\b', addr)
    postal_code = postal_code_match.group() if postal_code_match else ""
    if postal_code:
        addr = addr.replace(postal_code, '')

    parts = [part.strip() for part in addr.split(',') if part.strip()]

    sender_name = "NONE"
    country = "US"
    state = ""
    city = ""
    street = ""

    if parts:
        # 获取最后一个部分并去除空格后转为大写
        last_part = parts[-1].upper().replace(" ", "")
        if len(last_part) == 2:
            state = last_part
            parts.pop(-1)
        else:
            # 定义州名到缩写的映射
            state_abbr = {
                "ALABAMA": "AL",
                "ALASKA": "AK",
                "ARIZONA": "AZ",
                "ARKANSAS": "AR",
                "CALIFORNIA": "CA",
                "COLORADO": "CO",
                "CONNECTICUT": "CT",
                "DELAWARE": "DE",
                "FLORIDA": "FL",
                "GEORGIA": "GA",
                "HAWAII": "HI",
                "IDAHO": "ID",
                "ILLINOIS": "IL",
                "INDIANA": "IN",
                "IOWA": "IA",
                "KANSAS": "KS",
                "KENTUCKY": "KY",
                "LOUISIANA": "LA",
                "MAINE": "ME",
                "MARYLAND": "MD",
                "MASSACHUSETTS": "MA",
                "MICHIGAN": "MI",
                "MINNESOTA": "MN",
                "MISSISSIPPI": "MS",
                "MISSOURI": "MO",
                "MONTANA": "MT",
                "NEBRASKA": "NE",
                "NEVADA": "NV",
                "NEWHAMPSHIRE": "NH",
                "NEWJERSEY": "NJ",
                "NEWMEXICO": "NM",
                "NEWYORK": "NY",
                "NORTHCAROLINA": "NC",
                "NORTHDAKOTA": "ND",
                "OHIO": "OH",
                "OKLAHOMA": "OK",
                "OREGON": "OR",
                "PENNSYLVANIA": "PA",
                "RHODEISLAND": "RI",
                "SOUTHCAROLINA": "SC",
                "SOUTHDAKOTA": "SD",
                "TENNESSEE": "TN",
                "TEXAS": "TX",
                "UTAH": "UT",
                "VERMONT": "VT",
                "VIRGINIA": "VA",
                "WASHINGTON": "WA",
                "WESTVIRGINIA": "WV",
                "WISCONSIN": "WI",
                "WYOMING": "WY"
            }
            if last_part in state_abbr:
                state = state_abbr[last_part]
                parts.pop(-1)

    if parts:
        city = parts.pop(-1).title()

    if parts:
        street = ", ".join(parts).title()

    return {
        "发货人姓名": sender_name,
        "国家": country,
        "州/省": state,
        "城市": city,
        "街道地址": street,
        "邮政编码": postal_code
    }

def normalize_words(s):
    """分词并去除纯数字，便于比较"""
    return [word for word in s.lower().split() if not word.isdigit()]

def is_similar(a, b):
    """
    若 a 与 b 满足任一条件则认为相似：
      1. 一部分包含另一部分；
      2. 去掉数字后共有至少2个公共词。
    """
    a_low = a.lower()
    b_low = b.lower()
    if a_low in b_low or b_low in a_low:
        return True
    words_a = set(normalize_words(a))
    words_b = set(normalize_words(b))
    if len(words_a & words_b) >= 2:
        return True
    return False

def choose_preferred(a, b):
    """
    在两个相似部分中选择：
      - 若较短的部分带数字而较长的部分不带，则保留较短的部分；
      - 若两者均带数字，则保留较长的部分；
      - 否则默认保留较长的部分。
    """
    if len(a) < len(b):
        short, long = a, b
    else:
        short, long = b, a

    short_has_digit = any(ch.isdigit() for ch in short)
    long_has_digit = any(ch.isdigit() for ch in long)

    if short_has_digit and not long_has_digit:
        return short
    elif short_has_digit and long_has_digit:
        return long
    else:
        return long

def deduplicate_street_address(street, city, state):
    """
    对街道地址字段进行去重：
      1. 按逗号拆分各部分；
      2. 剔除与城市或州重复的部分；
      3. 当两个部分相似时，根据 choose_preferred() 保留较合适的部分；
      4. 最后将结果用空格拼接，并移除所有逗号。
    """
    parts = [p.strip() for p in street.split(',') if p.strip()]
    filtered = []
    for p in parts:
        if p.lower() == city.lower() or p.lower() == state.lower():
            continue
        if p.lower() == "nv" and state.lower() == "nevada":
            continue
        filtered.append(p)
    deduped = []
    for part in filtered:
        found = False
        for i, existing in enumerate(deduped):
            if is_similar(existing, part):
                preferred = choose_preferred(existing, part)
                deduped[i] = preferred
                found = True
                break
        if not found:
            deduped.append(part)
    final_address = " ".join(deduped)
    final_address = final_address.replace(",", "")
    return final_address

def extract_product_spec(text):
    """
    从页面文本中提取原始货品规格内容，
    取位于 “DOCUMENTS” 与 “About us” 之间的部分。
    """
    match = product_spec_pattern.search(text)
    return match.group(1).strip() if match else "NONE"

def parse_information_page(text):
    """
    从 INFORMATION 页中提取：
      1. 尺寸信息（Package Size部分，转换为CM和G）；
      2. Attributes部分（若存在）。
    返回：(dimensions_dict, attributes_info)
    """
    dimensions = {"长CM": "0", "宽CM": "0", "高CM": "0", "重量G": "0"}
    attributes_info = "NONE"
    idx_pkg = text.find("Package Size")
    if idx_pkg != -1:
        pkg_text = text[idx_pkg:]
        length_match = re.search(r"Length（in）:\s*([\d\.]+)", pkg_text)
        width_match  = re.search(r"Width（in）:\s*([\d\.]+)", pkg_text)
        height_match = re.search(r"Height（in）:\s*([\d\.]+)", pkg_text)
        weight_match = re.search(r"Weight（pound）:\s*([\d\.]+)", pkg_text)
        if length_match:
            dimensions["长CM"] = str(int(round(float(length_match.group(1)) * 2.54)))
        if width_match:
            dimensions["宽CM"] = str(int(round(float(width_match.group(1)) * 2.54)))
        if height_match:
            dimensions["高CM"] = str(int(round(float(height_match.group(1)) * 2.54)))
        if weight_match:
            dimensions["重量G"] = str(int(round(float(weight_match.group(1)) * 453.59237)))
        idx_attr = pkg_text.find("Attributes")
        if idx_attr != -1:
            attr_text = pkg_text[idx_attr + len("Attributes"):]
            idx_about = attr_text.find("About us")
            if idx_about != -1:
                attr_text = attr_text[:idx_about].strip()
            else:
                attr_text = attr_text.strip()
            if attr_text:
                attributes_info = attr_text
    return dimensions, attributes_info

def init_driver():
    chrome_options = Options()
    chrome_options.add_argument("--disable-gpu")
    # 如需手动登录，保持非无头模式
    # chrome_options.add_argument("--headless")
    chrome_options.add_argument("--window-size=1920,1080")
    return webdriver.Chrome(options=chrome_options)

def wait_for_page_load(driver, timeout=10):
    WebDriverWait(driver, timeout).until(
        lambda d: d.execute_script("return document.readyState") == "complete"
    )

def click_tab(driver, tab_name):
    try:
        xpath_expr = f"//ul[contains(@class, 'tabs_nav')]//button[normalize-space(translate(., 'abcdefghijklmnopqrstuvwxyz', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'))='{tab_name.upper()}']"
        tab = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, xpath_expr))
        )
        driver.execute_script("arguments[0].scrollIntoView(true);", tab)
        try:
            tab.click()
        except Exception as e:
            driver.execute_script("arguments[0].click();", tab)
        if tab_name.upper() == "INFORMATION":
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'Package Size')]"))
            )
        elif tab_name.upper() == "DOCUMENTS":
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'DOCUMENTS')]"))
            )
    except Exception as e:
        pass

def process_link(driver, url):
    driver.get(url)
    wait_for_page_load(driver, timeout=10)

    base_text = driver.find_element(By.TAG_NAME, "body").text
    original_spec = extract_product_spec(base_text)

    raw_address = extract_shipping_address_from_text(driver.page_source)
    parsed_address = parse_shipping_address(raw_address) if raw_address else {
        "发货人姓名": "NONE",
        "国家": "NONE",
        "州/省": "NONE",
        "城市": "NONE",
        "街道地址": "NONE",
        "邮政编码": ""
    }
    dedup_street = deduplicate_street_address(parsed_address["街道地址"], parsed_address["城市"], parsed_address["州/省"])

    result = {
        "原链接": url,
        "发货地址原始": raw_address,
        "图片URL": [img.get_attribute("src") for img in driver.find_elements(By.CSS_SELECTOR, ".small-img .item img")],
        "ProductCode": product_code_pattern.findall(base_text)[-1] if product_code_pattern.findall(base_text) else "",
        "shipping_fee": float(shipping_fee_pattern.search(base_text).group(1)) if shipping_fee_pattern.search(base_text) else 0,
        "selfPickup": driver.execute_script("return window.__NUXT__.data[0].prodInfo.selfPickup"),
        "中文名称": translate_text(driver.execute_script("return window.__NUXT__.data[0].prodInfo.title")),
        "英文名称": driver.execute_script("return window.__NUXT__.data[0].prodInfo.title"),
        "类目": " ".join([cat.get("categoryNameCn", "") for cat in driver.execute_script("return window.__NUXT__.data[0].prodInfo.categories")]),
        "变体": [
            {
                "sku": v.get("doi"),
                "price": v.get("price"),
                "inventory": v.get("inventory"),
                "attr_name": translate_text(v["attributes"][0]["name"]) if v.get("attributes") else "NONE",
                "spec_value": v["attributes"][0]["values"][0]["name"] if v.get("attributes") else "NONE"
            }
            for v in driver.execute_script("return window.__NUXT__.data[0].prodInfo.skuList")
        ],
        "货品规格": original_spec
    }

    click_tab(driver, "INFORMATION")
    info_text = driver.find_element(By.TAG_NAME, "body").text
    dimensions, attr_info = parse_information_page(info_text)
    result.update(dimensions)
    if attr_info != "NONE":
        result["货品规格"] = original_spec + " " + attr_info

    try:
        dim_list = sorted([
            int(result.get("长CM", "0")),
            int(result.get("宽CM", "0")),
            int(result.get("高CM", "0"))
        ])
        result["长CM"] = str(dim_list[0])
        result["宽CM"] = str(dim_list[1])
        result["高CM"] = str(dim_list[2])
    except Exception as e:
        pass

    click_tab(driver, "DOCUMENTS")
    docs_text = driver.find_element(By.TAG_NAME, "body").text
    if "No Documents" in docs_text:
        result["附件"] = "NONE"
    else:
        attachments = []
        anchors = driver.find_elements(By.XPATH, "//a")
        for a in anchors:
            href = a.get_attribute("href")
            if href and re.search(r"\.(pdf|jpg|jpeg|png)$", href, re.IGNORECASE):
                attachments.append(href)
        result["附件"] = attachments if attachments else "NONE"

    new_result = {
        "备注": result["原链接"],
        "包邮": "否" if result.get("selfPickup", 0) == 1 else "是",
        "发货人姓名": parsed_address["发货人姓名"],
        "国家": parsed_address["国家"],
        "州/省": parsed_address["州/省"],
        "城市": parsed_address["城市"],
        "街道地址": dedup_street,
        "邮政编码": parsed_address["邮政编码"],
        "图片": result["图片URL"],
        "主体SKU": result["ProductCode"],
        "中文名称": result["中文名称"],
        "英文名称": result["英文名称"],
        "类目": result["类目"],
        "长CM": result.get("长CM", "0"),
        "宽CM": result.get("宽CM", "0"),
        "高CM": result.get("高CM", "0"),
        "重量G": result.get("重量G", "0"),
        "附件": result.get("附件", "NONE")
    }

    specs = []
    sp = result.get("selfPickup", 0)
    shipping_fee = result.get("shipping_fee", 0)
    for spec in result["变体"]:
        try:
            orig_price = float(spec.get("price", 0))
        except:
            orig_price = 0.0
        new_price = orig_price if sp == 1 else orig_price + shipping_fee
        new_price = round(new_price, 2)
        new_spec = {
            "SKU货号": spec.get("sku", "NONE"),
            "价格": new_price,
            "库存": spec.get("inventory", "NONE"),
            "规格名称": spec.get("attr_name", "NONE"),
            "规格值": spec.get("spec_value", "NONE")
        }
        specs.append(new_spec)
    new_result["规格"] = specs
    new_result["货品详情"] = result.get("货品规格", "NONE")

    return new_result

def main():
    driver = init_driver()
    with open("NBLink.txt", encoding="utf-8") as f:
        links = [l.strip() for l in f if l.strip()]

    driver.get(links[0])
    input("请登录，登录完成后回车继续...")

    start_time = time.time()
    with open("NB_shangjia_results.json", "w", encoding="utf-8") as f_out:
        f_out.write("[\n")
        first = True
        for url in tqdm(links):
            result = process_link(driver, url)
            if not first:
                f_out.write(",\n")
            f_out.write(json.dumps(result, ensure_ascii=False, indent=2))
            first = False
        f_out.write("\n]")
    driver.quit()
    total_time = time.time() - start_time
    print(f"总耗时: {total_time:.2f} 秒")

if __name__ == "__main__":
    main()
