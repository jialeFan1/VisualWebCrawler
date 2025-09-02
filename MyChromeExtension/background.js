chrome.action.onClicked.addListener((tab) => {
  chrome.scripting.executeScript({
    target: { tabId: tab.id },
    function: extractAndDownloadLinks
  });
});

function extractAndDownloadLinks() {
  // 提取页面上所有 <a> 标签的 href 属性，并过滤掉空值
  const links = Array.from(document.querySelectorAll("a"))
    .map(a => a.href)
    .filter(href => href && href.trim() !== "");
  
  // 使用 Set 去重
  const uniqueLinks = [...new Set(links)];
  
  // 将链接以换行符分隔，组成文本内容
  const fileContent = uniqueLinks.join("\n");
  
  console.log("提取到的链接：", uniqueLinks);
  
  // 弹出确认对话框，询问是否下载 TXT 文件
  if (confirm("提取到 " + uniqueLinks.length + " 个链接，是否下载链接文件？")) {
    // 创建一个 Blob 对象
    const blob = new Blob([fileContent], { type: "text/plain" });
    // 生成临时 URL
    const url = URL.createObjectURL(blob);
    // 创建一个临时的 <a> 元素并设置下载属性
    const a = document.createElement("a");
    a.href = url;
    a.download = "links.txt";
    document.body.appendChild(a);
    a.click();
    // 清理临时元素和 URL
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }
}
