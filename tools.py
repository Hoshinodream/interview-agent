import math, os, re, requests, urllib.parse
from bs4 import BeautifulSoup

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Tool:
    name: str = ""
    description: str = ""

    def execute(self, args: str) -> str:
        raise NotImplementedError


class CalculatorTool(Tool):
    name = "calculator"
    description = "计算数学表达式 如 calculator(2**10/100)"

    def execute(self, args: str) -> str:
        clean = re.sub(r'[^\d\s+\-*/().,%^@e]', '', args)
        clean = clean.replace("^", "**")
        clean = clean.replace("×", "*").replace("÷", "/")
        try:
            safe = {"__builtins__": {}}
            for fn in ["abs", "round", "int", "float", "pow", "min", "max", "sum"]:
                safe[fn] = __builtins__[fn]
            for name in dir(math):
                if not name.startswith("_"):
                    safe[name] = getattr(math, name)
            return str(eval(clean, {"__builtins__": {}}, safe))
        except Exception as e:
            return f"计算错误: {e}"


class FileReaderTool(Tool):
    name = "read_file"
    description = "读取项目目录内的文件 如 read_file(PLAN.md)"

    ALLOWED_EXT = (".txt", ".md", ".py", ".json", ".csv")
    MAX_CHARS = 2000

    def execute(self, args: str) -> str:
        path = args.strip().strip("\"'")
        full_path = os.path.normpath(os.path.join(BASE_DIR, path))
        if not full_path.startswith(BASE_DIR):
            return "错误: 不允许读取项目目录外的文件"
        if not os.path.exists(full_path):
            return f"错误: 文件不存在 ({path})"
        if not any(path.lower().endswith(ext) for ext in self.ALLOWED_EXT):
            return f"错误: 不支持的文件类型，允许: {', '.join(self.ALLOWED_EXT)}"
        try:
            with open(full_path, "r", encoding="utf-8") as f:
                content = f.read()
            if len(content) > self.MAX_CHARS:
                content = content[:self.MAX_CHARS] + "\n\n...（文件过长，已截断）"
            return content
        except Exception as e:
            return f"读取失败: {e}"


class WebSearchTool(Tool):
    name = "web_search"
    description = "搜索网络内容 如 web_search(Python后端面试题)"

    def execute(self, args: str) -> str:
        query = args.strip().strip("\"'")
        try:
            from ddgs import DDGS
            with DDGS() as d:
                results = list(d.text(query, max_results=8, timelimit="y"))
            if not results:
                return "未找到相关结果"
            lines = []
            for i, r in enumerate(results, 1):
                title = r.get("title", "").strip()
                date = r.get("date", "")
                snippet = r.get("body", "").strip()
                url = r.get("href", "")
                date_str = f" ({date})" if date else ""
                lines.append(f"{i}. {title}{date_str}\n   摘要: {snippet[:150]}\n   链接: {url}")
            return "\n\n".join(lines)
        except Exception as e:
            return f"搜索失败: {e}"


class WebFetchTool(Tool):
    name = "web_fetch"
    description = "获取网页正文内容 如 web_fetch(https://example.com/article)"

    TIMEOUT = 10
    MAX_CHARS = 3000

    def execute(self, args: str) -> str:
        url = args.strip().strip("\"'")
        if not url.startswith(("http://", "https://")):
            return "错误: 仅支持 http/https 链接"
        try:
            parsed = urllib.parse.urlparse(url)
            hostname = parsed.hostname or ""
            if hostname in ("localhost", "127.0.0.1", "0.0.0.0", "[::1]") or \
               hostname.startswith(("192.168.", "10.", "172.16.", "172.17.",
                                    "172.18.", "172.19.", "172.2", "172.30.", "172.31.",
                                    "169.254.")):
                return "错误: 不允许访问内网地址"
        except Exception:
            return "错误: 无效的 URL"
        try:
            resp = requests.get(url, timeout=self.TIMEOUT, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            })
            resp.encoding = resp.apparent_encoding
            soup = BeautifulSoup(resp.text, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
                tag.decompose()
            text = soup.get_text(separator="\n", strip=True)
            lines = [line for line in text.split("\n") if len(line.strip()) > 20]
            content = "\n".join(lines)
            if len(content) > self.MAX_CHARS:
                content = content[:self.MAX_CHARS] + "\n\n...（内容过长，已截断）"
            return content if content else "页面内容为空"
        except requests.RequestException as e:
            return f"抓取失败: {e}"
        except Exception as e:
            return f"解析失败: {e}"


class UserFileTool(Tool):
    name = "read_user_file"
    description = "读取用户本地文件 如 read_user_file(C:/Users/xxx/resume.txt)"

    MAX_CHARS = 5000
    ALLOWED_ROOTS = [os.path.expanduser("~")]

    def execute(self, args: str) -> str:
        path = os.path.normpath(os.path.abspath(args.strip().strip("\"'")))
        if not any(path.startswith(r) for r in self.ALLOWED_ROOTS):
            return f"错误: 仅允许读取用户目录下的文件"
        if not os.path.exists(path):
            return f"错误: 文件不存在 ({path})"
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            if len(content) > self.MAX_CHARS:
                content = content[:self.MAX_CHARS] + "\n\n...（文件过大，已截断）"
            return content
        except Exception as e:
            return f"读取失败: {e}"


EXECUTOR = {
    "calculator": CalculatorTool(),
    "read_file": FileReaderTool(),
    "web_search": WebSearchTool(),
    "web_fetch": WebFetchTool(),
    "read_user_file": UserFileTool(),
}


def parse_all_actions(text):
    clean = re.sub(r'(\*\*)?Action:(\*\*)?', 'Action:', text)
    return re.findall(r"Action:\s*(\w+)\((.*?)\)", clean)


def execute_action(name, args):
    tool = EXECUTOR.get(name)
    if tool:
        return tool.execute(args)
    return f"未知工具: {name}"
