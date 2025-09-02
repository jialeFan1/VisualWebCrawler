import time
import math
import json
import html
import re
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from tqdm import tqdm  # 进度条

def init_driver():
    """
    初始化Chrome浏览器，配置选项（如无界面模式）
    """
    chrome_options = Options()
    # 若不需要显示浏览器窗口可启用 headless 模式
    # chrome_options.add_argument("--headless")
    chrome_options.add_argument("--disable-gpu")
    driver = webdriver.Chrome(options=chrome_options)
    return driver

def read_links(file_path="SaleYeeLink.txt"):
    """
    从指定的TXT文件中读取链接（每行一个链接）
    """
    with open(file_path, "r", encoding="utf-8") as f:
        links = [line.strip() for line in f if line.strip()]
    return links

def extract_page_text(driver):
    """
    获取整个页面的纯文本（不包含HTML标签）
    """
    body = driver.find_element(By.TAG_NAME, "body")
    return body.text

def extract_fields(page_text):
    """
    利用正则表达式从页面文本中提取所需字段，
    并对货品规格里的长、宽、高进行解析和排序（从大到小）。
    同时根据SKU所在行前两行确定中文名称和英文名称。
    """
    result = {}
    sku_match = re.search(r"SKU：\s*(\S+)", page_text)
    result["SKU"] = sku_match.group(1) if sku_match else ""

    price_match = re.search(r"(USD\s*\d+\.\d+)", page_text)
    result["价格"] = price_match.group(1).strip() if price_match else ""

    # 先尝试提取页面中首次出现的长、宽、高（备用）
    length_match = re.search(r"长（CM）：\s*([\d\.]+)", page_text)
    result["长（CM）"] = length_match.group(1) if length_match else ""
    width_match = re.search(r"宽（CM）：\s*([\d\.]+)", page_text)
    result["宽（CM）"] = width_match.group(1) if width_match else ""
    height_match = re.search(r"高（CM）：\s*([\d\.]+)", page_text)
    result["高（CM）"] = height_match.group(1) if height_match else ""
    weight_match = re.search(r"重量（G）：\s*([\d\.]+)", page_text)
    result["重量（G）"] = weight_match.group(1) if weight_match else ""

    stock_match = re.search(r"库存数量：\s*(\d+)", page_text)
    result["库存数量"] = stock_match.group(1) if stock_match else ""

    # 提取货品详情：从“长（CM）”开始到“历史记录”之前结束，剔除多余空行
    spec_match = re.search(r"(长（CM）.*?)(?=历史记录)", page_text, re.DOTALL)
    if spec_match:
        raw_spec = spec_match.group(1)
        spec_clean = re.sub(r'\n\s*\n', '\n', raw_spec).strip()
        result["货品规格"] = spec_clean
    else:
        result["货品规格"] = ""

    # 根据SKU所在行前两行确定中文名称和英文名称
    lines = page_text.splitlines()
    sku_index = None
    for i, line in enumerate(lines):
        if "SKU：" in line:
            sku_index = i
            break
    if sku_index is not None and sku_index >= 2:
        result["中文名称"] = lines[sku_index - 2].strip()
        result["英文名称"] = lines[sku_index - 1].strip()
    else:
        result["中文名称"] = ""
        result["英文名称"] = ""

    loc_match = re.search(r"首页\s+(.+)", page_text)
    result["类目"] = loc_match.group(1).strip() if loc_match else ""

    # 解析货品规格里的长宽高，并按照从大到小排序
    # 尝试从货品规格中匹配 "长（CM）：", "宽（CM）：", "高（CM）："
    dim_matches = re.findall(r"([长宽高])（CM）：\s*([\d\.]+)", result.get("货品规格", ""))
    if len(dim_matches) >= 3:
        # 提取所有数值，不考虑标签顺序
        dims = [float(match[1]) for match in dim_matches]
        dims_sorted_desc = sorted(dims, reverse=True)
        # 按照从大到小依次赋值：最大值为 高CM，中间值为 宽CM，最小值为 长CM
        result["高CM"] = str(int(dims_sorted_desc[0]))
        result["宽CM"] = str(int(dims_sorted_desc[1]))
        result["长CM"] = str(int(dims_sorted_desc[2]))
    else:
        # 如果无法从货品规格中匹配，则退回使用页面最早匹配的值（并排序从大到小）
        try:
            dims = [float(result["长（CM）"]), float(result["宽（CM）"]), float(result["高（CM）"])]
            dims_sorted_desc = sorted(dims, reverse=True)
            result["高CM"] = str(int(dims_sorted_desc[0]))
            result["宽CM"] = str(int(dims_sorted_desc[1]))
            result["长CM"] = str(int(dims_sorted_desc[2]))
        except Exception:
            pass

    return result

def extract_image_urls(driver):
    """
    从图片缩略图区域提取所有图片的 src 链接
    """
    urls = []
    try:
        imgs = driver.find_elements(By.CSS_SELECTOR, ".proimg-container img")
        for img in imgs:
            src = img.get_attribute("src")
            if src:
                urls.append(src)
    except Exception:
        pass
    return urls

def extract_attachment_urls(driver):
    """
    从附件区域提取所有附件链接。
    附件区域在点击“附件”按钮后，会渲染到 class 为 "choose_atta_div" 的容器中。
    """
    urls = []
    try:
        attachments = WebDriverWait(driver, 10).until(
            EC.presence_of_all_elements_located((By.CSS_SELECTOR, ".choose_atta_div a"))
        )
        for att in attachments:
            href = att.get_attribute("href")
            if href:
                urls.append(href)
    except Exception:
        pass
    return urls

def parse_shipping_address(address_str):
    """
    对地址进行高级解析，将原始地址转换为如下格式的字典：
      {
        "发货人姓名": "NONE",
        "国家": "US",
        "州/省": <大写缩写>,
        "城市": <城市>,
        "街道地址": <街道地址>,
        "邮政编码": <邮编>
      }
    解析思路：
      1. 移除 "C/O"（不区分大小写）并归一化空格；
      2. 将地址按空格拆分成 token；
      3. 检查前两个 token（合并后）是否构成完整州名（如 "NEW JERSEY"），如果是则提取并移除；
         否则检查第一个 token是否为州信息；
      4. 从剩余 token 中，自后向前寻找符合 ZIP 格式（5位数字，可能带“-4”）的 token，
         提取后仅保留前5位，并移除；
      5. 剩余 token 中，从头开始直到遇到第一个以数字开头的 token为城市部分，其余作为街道地址；
      6. 对街道地址进行去重处理：剔除在城市和州（同时加入州的全称）中已出现的单词（不区分大小写），
         并额外剔除与邮编完全匹配的 token；
      7. 若任一字段为空，则赋值为 "UNKNOWN"。
    """
    # 1. 移除 "C/O" 并归一化空格
    address_str = re.sub(r'\bC/O\b', '', address_str, flags=re.IGNORECASE)
    address_str = re.sub(r'\s+', ' ', address_str).strip()

    # 定义州对照表（全称及缩写，均为大写）
    state_mapping = {
        "ALABAMA": "AL", "ALASKA": "AK", "ARIZONA": "AZ", "ARKANSAS": "AR",
        "CALIFORNIA": "CA", "COLORADO": "CO", "CONNECTICUT": "CT", "DELAWARE": "DE",
        "FLORIDA": "FL", "GEORGIA": "GA", "HAWAII": "HI", "IDAHO": "ID",
        "ILLINOIS": "IL", "INDIANA": "IN", "IOWA": "IA", "KANSAS": "KS",
        "KENTUCKY": "KY", "LOUISIANA": "LA", "MAINE": "ME", "MARYLAND": "MD",
        "MASSACHUSETTS": "MA", "MICHIGAN": "MI", "MINNESOTA": "MN", "MISSISSIPPI": "MS",
        "MISSOURI": "MO", "MONTANA": "MT", "NEBRASKA": "NE", "NEVADA": "NV",
        "NEW HAMPSHIRE": "NH", "NEW JERSEY": "NJ", "NEW MEXICO": "NM", "NEW YORK": "NY",
        "NORTH CAROLINA": "NC", "NORTH DAKOTA": "ND", "OHIO": "OH", "OKLAHOMA": "OK",
        "OREGON": "OR", "PENNSYLVANIA": "PA", "RHODE ISLAND": "RI", "SOUTH CAROLINA": "SC",
        "SOUTH DAKOTA": "SD", "TENNESSEE": "TN", "TEXAS": "TX", "UTAH": "UT",
        "VERMONT": "VT", "VIRGINIA": "VA", "WASHINGTON": "WA", "WEST VIRGINIA": "WV",
        "WISCONSIN": "WI", "WYOMING": "WY"
    }

    tokens = address_str.split()

    # 默认结果
    state = "UNKNOWN"
    city = "UNKNOWN"
    street = "UNKNOWN"
    zip_code = "UNKNOWN"

    # 2. 检查前两个 token（合并后）是否构成完整州名
    if len(tokens) >= 2:
        first_two = " ".join(tokens[:2]).upper()
        if first_two in state_mapping:
            state = state_mapping[first_two]
            tokens = tokens[2:]
    # 否则，检查第一个 token
    if state == "UNKNOWN" and tokens:
        first_token = tokens[0].upper()
        if first_token in state_mapping.values():
            state = first_token
            tokens = tokens[1:]
        else:
            for full, abbr in state_mapping.items():
                if first_token == full:
                    state = abbr
                    tokens = tokens[1:]
                    break

    # 3. 从后向前寻找符合 ZIP 格式的 token（5位数字，可能带“-4”）
    for i in range(len(tokens)-1, -1, -1):
        if re.match(r'^\d{5}(?:-\d{4})?$', tokens[i]):
            zip_code = tokens[i]
            tokens.pop(i)
            break
    # 保留邮编前5位
    if '-' in zip_code:
        zip_code = zip_code.split('-')[0]

    # 4. 划分城市与街道：从头开始，直到遇到第一个以数字开头的 token为城市部分
    city_tokens = []
    street_tokens = []
    found_street = False
    for token in tokens:
        if not found_street and re.match(r'^\d', token):
            found_street = True
        if not found_street:
            city_tokens.append(token)
        else:
            street_tokens.append(token)
    if city_tokens:
        city = " ".join(city_tokens)
    if street_tokens:
        street = " ".join(street_tokens)

    # 5. 去重处理：剔除街道地址中在城市、州全称及邮编中已出现的单词
    state_full = ""
    for full, abbr in state_mapping.items():
        if abbr == state:
            state_full = full
            break
    ref_words = set(city.lower().split())
    if state_full:
        ref_words |= set(state_full.lower().split())
    ref_words.add(zip_code)  # 将邮编也加入参考
    def clean_token(token):
        parts = re.split(r'(\W+)', token)
        parts = [p for p in parts if p.strip() != ""]
        cleaned = []
        for p in parts:
            if p.lower() in ref_words:
                continue
            cleaned.append(p)
        return "".join(cleaned)
    cleaned_street_tokens = []
    for token in street.split():
        if token == zip_code:
            continue  # 跳过与邮编完全匹配的 token
        ct = clean_token(token)
        if ct:
            cleaned_street_tokens.append(ct)
    if cleaned_street_tokens:
        street = " ".join(cleaned_street_tokens)
    else:
        street = "UNKNOWN"

    # 6. 缺省值处理
    if not state:
        state = "UNKNOWN"
    if not city:
        city = "UNKNOWN"
    if not zip_code:
        zip_code = "UNKNOWN"

    return {
        "发货人姓名": "NONE",
        "国家": "US",
        "州/省": state,
        "城市": city,
        "街道地址": street,
        "邮政编码": zip_code
    }

def extract_shipping_address(driver):
    """
    从隐藏的 div（class="hideDefaultSkuData"）中提取 WarehouseSendAddressList 内的地址，
    并调用高级解析函数转换为指定格式的地址字典。
    """
    try:
        elem = driver.find_element(By.CSS_SELECTOR, "div.hideDefaultSkuData")
        raw_text = elem.get_attribute("innerHTML")
        decoded_text = html.unescape(raw_text)
        data = json.loads(decoded_text)
        send_list = data.get("WarehouseSendAddressList", [])
        if send_list and isinstance(send_list, list):
            first_item = send_list[0]
            address_list = first_item.get("AddressList", [])
            if address_list:
                raw_address = address_list[0]
                return parse_shipping_address(raw_address)
        return {
            "发货人姓名": "NONE",
            "国家": "US",
            "州/省": "UNKNOWN",
            "城市": "UNKNOWN",
            "街道地址": "UNKNOWN",
            "邮政编码": "UNKNOWN"
        }
    except Exception:
        return {
            "发货人姓名": "NONE",
            "国家": "US",
            "州/省": "UNKNOWN",
            "城市": "UNKNOWN",
            "街道地址": "UNKNOWN",
            "邮政编码": "UNKNOWN"
        }

def process_link(driver, url):
    """
    处理单个链接：
      1. 打开页面并等待加载；
      2. 检查页面中是否存在 “发货区域：US”，若不满足则跳过该链接；
      3. 提取页面文本和其他字段；
      4. 点击“附件”按钮（触发附件内容显示），再提取附件链接；
      5. 将原链接保存到字段 "原链接"；
      6. 返回所有提取字段。
    """
    driver.get(url)
    time.sleep(3)  # 等待页面加载
    page_text = extract_page_text(driver)
    # 检查发货区域是否包含 "US"
    if not re.search(r"发货区域：(?=(?:[^\n]*\n){0,5}[^\n]*US)", page_text):
        print(f"跳过链接 {url} ，发货区域后面5行内不包含 US")
        return None


    fields = extract_fields(page_text)
    fields["图片URL"] = extract_image_urls(driver)
    fields["发货地址"] = extract_shipping_address(driver)
    fields["原链接"] = url

    try:
        attachment_button = driver.find_element(
            By.XPATH, "//*[contains(text(), '附件') and (self::a or self::button or self::li)]"
        )
        attachment_button.click()
        time.sleep(2)  # 等待附件区域加载
    except Exception:
        pass

    attachments = extract_attachment_urls(driver)
    fields["附件"] = attachments if attachments else ["NONE"]
    return fields

def parse_price(price_str):
    """
    从类似 "USD 157.32" 的字符串中解析出价格，返回 float 类型
    """
    if price_str.startswith("USD"):
        try:
            return float(price_str.replace("USD", "").strip())
        except Exception:
            return 0.0
    try:
        return float(price_str)
    except:
        return 0.0

def stream_write_results_json(driver, links, filename="saleyee_shangjia_results.json"):
    """
    流式写入 JSON 文件，每处理完一个链接就写入一条记录，
    避免将所有结果存入内存中。输出的 JSON 文件为数组格式。
    """
    with open(filename, "w", encoding="utf-8") as f:
        f.write("[\n")
        first = True
        for url in tqdm(links, desc="Processing links", unit="link"):
            try:
                item = process_link(driver, url)
            except Exception as e:
                print(f"处理链接 {url} 时出错: {e}")
                continue

            if item is None:
                continue  # 跳过不符合发货区域条件的链接

            price_value = parse_price(item.get("价格", "0"))
            try:
                stock_value = int(item.get("库存数量", "0"))
            except:
                stock_value = 0
            shipping_address = item.get("发货地址", {})
            output_item = {
                "备注": item.get("原链接", ""),
                "包邮": "是",
                **shipping_address,
                "图片": item.get("图片URL", []),
                "主体SKU": "YS" + item.get("SKU", ""),
                "中文名称": item.get("中文名称", ""),
                "英文名称": item.get("英文名称", ""),
                "类目": item.get("类目", ""),
                "长CM": item.get("长CM", ""),
                "宽CM": item.get("宽CM", ""),
                "高CM": item.get("高CM", ""),
                "重量G": item.get("重量（G）", ""),
                "附件": item.get("附件", ["NONE"]),
                "规格": [
                    {
                        "SKU货号": item.get("SKU", ""),
                        "价格": price_value,
                        "库存": stock_value,
                        "规格名称": "NONE",
                        "规格值": "NONE"
                    }
                ],
                "货品详情": item.get("货品规格", "")
            }
            if not first:
                f.write(",\n")
            json.dump(output_item, f, ensure_ascii=False, indent=4)
            first = False
        f.write("\n]")

def main():
    driver = init_driver()
    links = read_links("SaleYeeLink.txt")
    if not links:
        driver.quit()
        return

    print("登陆后回车继续")
    driver.get(links[0])
    input()  # 登录完成后回车继续

    start_time = time.perf_counter()
    stream_write_results_json(driver, links)
    elapsed = time.perf_counter() - start_time

    driver.quit()
    print(f"所有链接处理完毕，总耗时 {elapsed:.2f} 秒")

if __name__ == "__main__":
    main()
