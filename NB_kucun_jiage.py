import time
import json
import re
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from tqdm import tqdm

def init_driver():
    """
    初始化Chrome浏览器
    """
    chrome_options = Options()
    chrome_options.add_argument("--disable-gpu")
    # 如果不需要显示浏览器窗口，可启用 headless 模式
    # chrome_options.add_argument("--headless")
    return webdriver.Chrome(options=chrome_options)

def process_link(driver, url):
    """
    处理单个链接：
      1. 打开页面并等待加载；
      2. 提取页面中运用 __NUXT__ 数据的 skuList、shipping fee 以及 selfPickup；
      3. 对每个变体计算价格（若 selfPickup 为 1，则不加运费，否则加上运费）；
      4. 返回每个变体的记录，每条记录仅包含：
         - 备注（原链接）
         - SKU货号
         - 价格
         - 库存
    """
    driver.get(url)
    time.sleep(3)  # 等待页面加载

    # 获取页面文本（用于提取运费信息）
    base_text = driver.find_element(By.TAG_NAME, "body").text

    # 提取运费，形如 "Est. shipping fee $X.XX"
    shipping_fee = 0.0
    fee_match = re.search(r"Est\. shipping fee\s*\$([\d\.]+)", base_text)
    if fee_match:
        try:
            shipping_fee = float(fee_match.group(1))
        except Exception as e:
            print(f"运费转换错误: {e}")

    # 获取 selfPickup 标识（1 表示自提，0 表示非自提）
    try:
        selfPickup = driver.execute_script("return window.__NUXT__.data[0].prodInfo.selfPickup")
    except Exception as e:
        print(f"获取 selfPickup 失败: {e}")
        selfPickup = 0

    # 获取变体信息列表
    try:
        sku_list = driver.execute_script("return window.__NUXT__.data[0].prodInfo.skuList")
    except Exception as e:
        print(f"获取 skuList 失败: {e}")
        sku_list = []

    records = []
    for variant in sku_list:
        try:
            orig_price = float(variant.get("price", 0))
        except Exception as e:
            print(f"价格转换错误: {e}")
            orig_price = 0.0
        # 若 selfPickup 为 1，则价格不加运费，否则加上运费
        new_price = orig_price if selfPickup == 1 else orig_price + shipping_fee
        # 保留两位小数
        new_price = round(new_price, 2)
        # 注意调整键的顺序：先“备注”，再“SKU货号”，然后“价格”，最后“库存”
        record = {
            "备注": url,
            "SKU货号": variant.get("doi", "NONE"),
            "价格": new_price,
            "库存": variant.get("inventory", "NONE")
        }
        records.append(record)
    return records

def main():
    driver = init_driver()
    # 读取链接，每行一个链接
    with open("NBLink.txt", encoding="utf-8") as f:
        links = [l.strip() for l in f if l.strip()]

    if not links:
        print("未找到链接，请检查 NBLink.txt 文件")
        driver.quit()
        return

    # 用第一个链接用于登录（如果需要登录），登录完成后回车继续
    driver.get(links[0])
    input("登录完成后回车继续...")

    all_records = []
    for url in tqdm(links, desc="Processing links"):
        try:
            recs = process_link(driver, url)
            all_records.extend(recs)
            print(f"已处理：{url}")
        except Exception as e:
            print(f"处理链接时发生错误 {url}: {e}")

    driver.quit()

    # 将结果写入文件，按照指定格式输出
    with open("NB_kucun_jiage_results.json", "w", encoding="utf-8") as f_out:
        f_out.write("[\n")
        for i, record in enumerate(all_records):
            record_str = json.dumps(record, ensure_ascii=False)
            if i < len(all_records) - 1:
                f_out.write(record_str + ",\n")
            else:
                f_out.write(record_str + "\n")
        f_out.write("]")

    print("所有链接处理完毕，结果已保存到 NB_kucun_jiage_results.json")

if __name__ == "__main__":
    main()
