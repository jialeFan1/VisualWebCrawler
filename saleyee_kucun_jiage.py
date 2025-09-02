import time
import json
import re
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options

def init_driver():
    """
    初始化Chrome浏览器
    """
    chrome_options = Options()
    # 如不需要显示浏览器窗口，可启用 headless 模式（此处未启用）
    chrome_options.add_argument("--disable-gpu")
    driver = webdriver.Chrome(options=chrome_options)
    return driver

def read_links(file_path="SaleYeeLink.txt"):
    """
    从TXT文件中读取链接（每行一个链接）
    """
    with open(file_path, "r", encoding="utf-8") as f:
        links = [line.strip() for line in f if line.strip()]
    return links

def extract_page_text(driver):
    """
    获取整个页面的纯文本（不包含 HTML 标签）
    """
    return driver.find_element(By.TAG_NAME, "body").text

def extract_fields(page_text):
    """
    利用正则表达式从页面文本中提取所需字段：SKU、价格和库存数量
    """
    result = {}
    # 提取 SKU，例如 "SKU：82598384"
    sku_match = re.search(r"SKU：\s*(\S+)", page_text)
    result["SKU"] = sku_match.group(1).strip() if sku_match else ""

    # 提取价格，例如 "USD 157.32"
    price_match = re.search(r"(USD\s*\d+\.\d+)", page_text)
    result["价格"] = price_match.group(1).strip() if price_match else ""

    # 提取库存数量，例如 "库存数量：1225"
    stock_match = re.search(r"库存数量：\s*(\d+)", page_text)
    result["库存数量"] = stock_match.group(1) if stock_match else ""

    return result

def process_link(driver, url):
    """
    处理单个链接：
    1. 打开页面并等待加载；
    2. 提取页面文本和所需字段；
    3. 保存原链接到 "原链接" 字段；
    4. 返回所有提取字段。
    """
    print("正在处理链接：", url)
    driver.get(url)
    time.sleep(3)  # 等待页面加载
    page_text = extract_page_text(driver)
    fields = extract_fields(page_text)
    fields["原链接"] = url
    return fields

def parse_price(price_str):
    """
    从类似 "USD 157.32" 的字符串中解析出价格，返回浮点数（保留小数）
    """
    if price_str.startswith("USD"):
        try:
            value = float(price_str.replace("USD", "").strip())
            return value
        except Exception as e:
            print("价格转换出错：", e)
            return 0.0
    return 0.0

def main():
    driver = init_driver()
    links = read_links("SaleYeeLink.txt")
    if not links:
        print("未找到链接，请检查 SaleYeeLink.txt 文件")
        driver.quit()
        return

    # 打开第一个链接，等待登录（如果需要）
    print("正在打开第一个链接，请在浏览器中完成登录（如果需要）。")
    driver.get(links[0])
    input("登录完成后请按回车键继续...")

    output_filename = "saleyee_kucun_jiage_result.json"
    with open(output_filename, "w", encoding="utf-8") as f:
        f.write("[\n")
        first_record = True
        for url in links:
            try:
                result = process_link(driver, url)
                # 解析价格
                price_value = parse_price(result.get("价格", ""))
                # 转换库存为整数
                try:
                    stock_value = int(result.get("库存数量", "0"))
                except Exception as e:
                    stock_value = 0
                output_item = {
                    "备注": result.get("原链接", ""),
                    "SKU货号": result.get("SKU", ""),
                    "价格": price_value,
                    "库存": stock_value
                }
                if not first_record:
                    f.write(",\n")
                else:
                    first_record = False
                f.write(json.dumps(output_item, ensure_ascii=False))
                print("已处理：", url)
            except Exception as e:
                print("处理链接时发生错误：", url, e)
        f.write("\n]")
    print("结果已保存到", output_filename)
    driver.quit()

if __name__ == "__main__":
    main()
