import re
import requests

def extract_product_codes(html_text):
    """
    从HTML文本中提取所有的产品代码，可以匹配形如 'Prod Code: YINGX2WC03'
    或 '/detail/4FJ7T1VPNY' 的字符串。
    返回提取到的产品代码列表，例如 ['YINGX2WC03', '4FJ7T1VPNY']，
    若未找到则返回 None。
    """
    # 使用非捕获组匹配 'Prod Code:' 或 '/detail/' 后面的产品代码（由大写字母和数字组成）
    pattern = r'(?:Prod\s*Code:\s*|/detail/)([A-Z0-9]+)'
    codes = re.findall(pattern, html_text)
    return codes if codes else None

def process_links(input_file, output_file):
    output_urls = []

    # 读取每个链接（每行一个），并去除空行
    with open(input_file, 'r', encoding='utf-8') as f:
        links = [line.strip() for line in f if line.strip()]

    # 对输入链接进行去重处理（保持原始顺序）
    links = list(dict.fromkeys(links))

    # 遍历所有链接
    for link in links:
        try:
            response = requests.get(link, timeout=10)
            if response.status_code == 200:
                product_codes = extract_product_codes(response.text)
                if product_codes:
                    for code in product_codes:
                        new_url = f"https://mall.neobund.com/detail/{code}"
                        output_urls.append(new_url)
                        print(f"成功处理：{link} -> {new_url}")
                else:
                    print(f"在 {link} 未找到产品代码")
            else:
                print(f"访问 {link} 出错，状态码：{response.status_code}")
        except Exception as e:
            print(f"处理 {link} 时出现异常：{e}")

    # 对生成的 URL 进行去重（保持原始顺序）
    output_urls = list(dict.fromkeys(output_urls))

    # 将新构造的链接写入输出文件
    with open(output_file, 'w', encoding='utf-8') as f:
        for url in output_urls:
            f.write(url + "\n")

if __name__ == "__main__":
    input_file = "NB_GetLinks.txt"
    output_file = "NBLink.txt"
    process_links(input_file, output_file)
