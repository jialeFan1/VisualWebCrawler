import re
import requests

def extract_skus_from_html(html_content):
    """
    利用正则表达式提取所有形如 "item/数字" 的SKU，
    返回一个去重后的 SKU 集合
    """
    # 正则表达式匹配 "item/" 后面紧跟的数字，并以单词边界结束
    pattern = r'item/(\d+)\b'
    # 使用 re.IGNORECASE 使匹配不区分大小写
    skus = re.findall(pattern, html_content, re.IGNORECASE)
    return set(skus)

def generate_links_from_skus(skus):
    """
    根据 SKU 集合生成链接列表，格式为:
    https://www.saleyee.cn/item/{SKU}.html
    """
    links = [f"https://www.saleyee.cn/item/{sku}.html" for sku in skus]
    return links

def fetch_html(url):
    """
    请求指定 URL 并返回页面 HTML 内容，
    出现异常或状态码非200时返回空字符串
    """
    try:
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            return response.text
        else:
            print(f"获取 {url} 时返回状态码 {response.status_code}")
            return ""
    except Exception as e:
        print(f"获取 {url} 时发生异常: {e}")
        return ""

def main():
    input_file = "SaleYee_GetLinks.txt"      # 输入文件，每行一个链接
    output_file = "SaleYeeLink.txt"   # 输出文件保存生成的 SKU 链接

    global_skus = set()

    # 读取输入文件中的所有链接
    with open(input_file, "r", encoding="utf-8") as f:
        urls = [line.strip() for line in f if line.strip()]

    # 遍历每个链接，获取HTML页面并提取 SKU
    for url in urls:
        print(f"处理 {url} ...")
        html_content = fetch_html(url)
        if html_content:
            skus = extract_skus_from_html(html_content)
            print(f"在 {url} 中提取到 {len(skus)} 个 SKU")
            global_skus.update(skus)
        else:
            print(f"{url} 无法获取内容")

    # 根据全局 SKU 生成目标链接
    links = generate_links_from_skus(global_skus)
    unique_links = sorted(set(links))

    # 将生成的链接写入到输出文件，每行一个
    with open(output_file, "w", encoding="utf-8") as f:
        for link in unique_links:
            f.write(link + "\n")
    print(f"共提取 {len(unique_links)} 个 SKU 链接，结果已保存到 {output_file}")

if __name__ == "__main__":
    main()
