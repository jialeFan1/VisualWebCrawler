// 全局变量，用于存储每个链接及其对应的提取结果
let extractionResults = [];

// 1. 读取当前标签页的全部文字
document.getElementById('readBtn').addEventListener('click', async () => {
  let [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  chrome.scripting.executeScript({
    target: { tabId: tab.id },
    function: getPageText
  }, (results) => {
    if (results && results[0] && results[0].result) {
      document.getElementById('content').innerText = results[0].result;
    }
  });
});

// 2. 处理链接（预览页面内容）
// 从上传的 TXT 文件中读取链接，依次打开并获取页面内容预览（前100字符）
document.getElementById('processLinksBtn').addEventListener('click', () => {
  const fileInput = document.getElementById('fileInput');
  if (fileInput.files.length === 0) {
    alert('请选择TXT文件');
    return;
  }
  const file = fileInput.files[0];
  const reader = new FileReader();
  reader.onload = function(e) {
    const text = e.target.result;
    const lines = text.split(/\r?\n/).filter(line => line.trim() !== '');
    processLinks(lines);
  };
  reader.readAsText(file);
});

// 3. 处理链接并提取数字
// 读取 TXT 文件中每个链接，打开后查找指定文本后的数字，再关闭页面
document.getElementById('processLinksExtractBtn').addEventListener('click', () => {
  const fileInput = document.getElementById('fileInput');
  if (fileInput.files.length === 0) {
    alert('请选择TXT文件');
    return;
  }
  const pattern = document.getElementById('patternInput').value;
  if (!pattern) {
    alert('请输入指定文本');
    return;
  }
  extractionResults = []; // 清空之前的结果
  const file = fileInput.files[0];
  const reader = new FileReader();
  reader.onload = function(e) {
    const text = e.target.result;
    const lines = text.split(/\r?\n/).filter(line => line.trim() !== '');
    processLinksExtract(lines, pattern);
  };
  reader.readAsText(file);
});

// 4. 当前页面提取数字（调试用）
document.getElementById('extractBtn').addEventListener('click', async () => {
  const pattern = document.getElementById('patternInput').value;
  if (!pattern) {
    alert('请输入指定文本');
    return;
  }
  let [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  chrome.scripting.executeScript({
    target: { tabId: tab.id },
    function: extractDigitsAfterPattern,
    args: [pattern]
  }, (results) => {
    if (results && results[0] && results[0].result !== undefined) {
      document.getElementById('content').innerHTML += `<p>当前页面提取结果：${results[0].result}</p>`;
    } else {
      document.getElementById('content').innerHTML += `<p>未找到匹配数字</p>`;
    }
  });
});

// 5. 导出提取结果为TXT文件
document.getElementById('exportBtn').addEventListener('click', () => {
  if (extractionResults.length === 0) {
    alert('没有提取结果');
    return;
  }
  let txtContent = "";
  extractionResults.forEach(item => {
    // 每个结果写两行：第一行为链接，第二行为提取的数字
    txtContent += item.url + "\n" + item.result + "\n";
  });
  const blob = new Blob([txtContent], { type: "text/plain" });
  const downloadUrl = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = downloadUrl;
  a.download = "extraction_results.txt";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(downloadUrl);
});

// 根据链接数组，依次处理每个链接（获取预览文本）
async function processLinks(links) {
  const resultsDiv = document.getElementById('content');
  resultsDiv.innerHTML = ''; // 清空显示区
  for (let url of links) {
    resultsDiv.innerHTML += `<p>正在处理：${url}</p>`;
    await processLink(url);
  }
}

// 根据链接数组及指定文本，依次处理每个链接，提取数字信息
async function processLinksExtract(links, pattern) {
  const resultsDiv = document.getElementById('content');
  resultsDiv.innerHTML = ''; // 清空显示区
  for (let url of links) {
    resultsDiv.innerHTML += `<p>正在处理：${url}</p>`;
    await processLinkExtract(url, pattern);
  }
}

// 打开指定链接，获取页面内容预览（前100字符），然后关闭标签页
function processLink(url) {
  return new Promise((resolve) => {
    chrome.tabs.create({ url: url, active: false }, (tab) => {
      if (chrome.runtime.lastError) {
        console.error(chrome.runtime.lastError.message);
        resolve();
        return;
      }
      // 延时2秒，等待页面加载（如需更稳定可调整或使用更复杂的方法）
      setTimeout(() => {
        chrome.scripting.executeScript({
          target: { tabId: tab.id },
          function: getPageText
        }, (results) => {
          if (results && results[0] && results[0].result) {
            const textContent = results[0].result;
            document.getElementById('content').innerHTML += `<p>${url} 内容预览：${textContent.substring(0, 100)}...</p>`;
          }
          chrome.tabs.remove(tab.id, () => {
            resolve();
          });
        });
      }, 2000);
    });
  });
}

// 打开指定链接，提取指定文本后的数字，再关闭标签页
function processLinkExtract(url, pattern) {
  return new Promise((resolve) => {
    chrome.tabs.create({ url: url, active: false }, (tab) => {
      if (chrome.runtime.lastError) {
        console.error(chrome.runtime.lastError.message);
        resolve();
        return;
      }
      setTimeout(() => {
        chrome.scripting.executeScript({
          target: { tabId: tab.id },
          function: extractDigitsAfterPattern,
          args: [pattern]
        }, (results) => {
          let extractResult = "";
          if (results && results[0] && results[0].result !== undefined) {
            extractResult = results[0].result;
            document.getElementById('content').innerHTML += `<p>${url} 提取结果：${extractResult}</p>`;
            extractionResults.push({ url: url, result: extractResult });
          }
          chrome.tabs.remove(tab.id, () => {
            resolve();
          });
        });
      }, 2000);
    });
  });
}

// 在页面上下文中执行的函数，返回页面内的全部文字信息
function getPageText() {
  return document.body.innerText;
}

// 在页面上下文中执行的函数，查找指定文本之后紧跟的数字（遇非数字字符结束）
function extractDigitsAfterPattern(pattern) {
  const fullText = document.body.innerText;
  const index = fullText.indexOf(pattern);
  if (index === -1) {
    return "指定文本未找到";
  }
  const subText = fullText.substring(index + pattern.length);
  const match = subText.match(/^\s*(\d+)/);
  if (match) {
    return match[1];
  }
  return "未找到数字";
}
