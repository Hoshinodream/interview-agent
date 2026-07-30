# 面试模拟助手 · Interview Simulator AI Agent

> 基于 ReAct 模式的 AI 面试模拟桌面应用 — 自动搜索真实面试题，扮演面试官，中英文全场景自适应。
>
> *A ReAct-pattern AI Agent desktop app that searches real interview questions online and conducts mock interviews in any domain, with adaptive difficulty and session history.*

---

## Preview

| 主界面 | 面试进行中 | 历史会话 |
|--------|----------|---------|
| ![main](screenshots/main.png) | ![interview](screenshots/interview.png) | ![history](screenshots/history.png) |

---

## Features

- **实时搜索** — 通过 `web_search` + `web_fetch` 搜索近一年真实面试题和面经
- **全场景自适应** — 一句话描述面试场景（"阿里 P6 后端" / "浙大 CS 考研复试"），LLM 自动分析并适配风格
- **流式输出** — DeepSeek V4 Flash API 流式 API，逐字显示，无需等待完整生成
- **5 个工具** — `calculator` / `read_file` / `web_search` / `web_fetch` / `read_user_file`
- **难度自适应** — 初级 / 中级 / 高级 / Agent 自适应（动态评估用户水平升降难度）
- **文件上传** — 上传简历或笔记，LLM 总结关键要点，面试时自动引用
- **历史会话** — 自动保存每次面试记录，支持加载、删除，最多保留 50 条
- **来源标注** — 每道面试题标注信息来源（网页链接 / 用户资料 / 自创题）

---

## Quick Start

### Requirements

- Python 3.10+
- DeepSeek API Key（[免费申请](https://platform.deepseek.com/)）

### Launch (Python)

```bash
pip install -r requirements.txt
python app.py
```

### Launch (Standalone EXE)

Download `InterviewSimulator.exe` from [Releases](https://github.com/Hoshinodream/interview-agent/releases/tag/v1.0) and double-click to run. No Python or pip required.

To build the EXE yourself:
```bash
pip install pyinstaller
pyinstaller --onefile --noconsole --name InterviewSimulator app.py
# Output: dist/InterviewSimulator.exe
```

### Usage

1. 输入 DeepSeek API Key
2. 在"面试场景"中描述你需要的面试类型（如：`去阿里巴巴面试Python后端P6岗位`）
3. 选择难度等级
4. 点击「开始模拟」— Agent 自动搜索、出题、点评
5. 回答后点击「发送」— Agent 给出点评并追问下一题

---

## Architecture

```
┌─────────────────────────────────────────────────┐
│                     app.py                       │
│            (CustomTkinter GUI)                   │
│  ┌───────┐  ┌──────────┐  ┌─────────────────┐  │
│  │ Sidebar│  │ Chat Box │  │ Input + Buttons │  │
│  └───────┘  └──────────┘  └─────────────────┘  │
└──────────┬──────────────────────────────────────┘
           │  events (queue + thread)
           ▼
┌─────────────────────────────────────────────────┐
│                react_agent.py                    │
│              (ReAct Agent Loop)                  │
│   Thinking → Action → Observation → Answer      │
│   run_turn_stream() — streaming API             │
└──────────┬──────────────────────────────────────┘
           │  parse_all_actions() + execute_action()
           ▼
┌─────────────────────────────────────────────────┐
│                  tools.py                        │
│            (5 Tool Implementations)              │
│  calculator  │  read_file  │  web_search         │
│  web_fetch   │  read_user_file                   │
└─────────────────────────────────────────────────┘
           │
           ▼
     DeepSeek V4 Flash API
```

### Data Flow

```
User Input
  → app.py: _agent_start() queues a background thread
  → react_agent.py: run_turn_stream() calls DeepSeek streaming API
  → LLM outputs: Action: web_search(...) / Action: web_fetch(...)
  → tools.py: parse_all_actions() → execute_action() → real results
  → Observation injected back to LLM context
  → LLM outputs: Final Answer: [question or feedback]
  → app.py: event queue → _handle_event() → update chat UI
```

---

## Project Structure

```
interview-agent/
├── app.py              # CustomTkinter GUI desktop interface
├── react_agent.py      # ReAct agent loop + interview system prompt
├── tools.py            # 5 tool implementations
├── requirements.txt    # Python dependencies
├── run.bat             # One-click launcher (auto-install + run)
├── .gitignore
├── README.md
└── screenshots/        # App screenshots
```

---

## Tools

| Tool | Description |
|------|-------------|
| `calculator` | Safe math expression evaluator (restricted builtins) |
| `read_file` | Read files inside project directory |
| `web_search` | Search web via DuckDuckGo (time-limited to 1 year) |
| `web_fetch` | Fetch and extract text content from URLs |
| `read_user_file` | Read user-uploaded files (restricted to home directory) |

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| UI | CustomTkinter (native Windows desktop) |
| LLM | DeepSeek V4 Flash API |
| Agent Pattern | ReAct (Reasoning + Acting) |
| Search | DDGS (DuckDuckGo Search) |
| Web Parsing | BeautifulSoup + requests |
| Streaming | OpenAI-compatible streaming protocol |

---

## Why This Project?

This project was built by an undergraduate student in Intelligent Science & Technology
as a portfolio piece and interview preparation tool. It demonstrates:

- **ReAct agent design pattern** — the foundation of LangGraph, CrewAI, AutoGen
- **Tool abstraction** — 5 pluggable tools with unified interface
- **Streaming API integration** — real-time text display
- **Desktop UI development** — native Windows app with CustomTkinter
- **Multi-threading** — background agent loop + UI event queue
- **Security awareness** — path restrictions, internal network blocking, safe eval

---

## Screenshots

<details>
<summary>Click to expand</summary>

- `screenshots/main.png` — Main window with welcome screen
- `screenshots/interview.png` — Interview in progress with streaming output
- `screenshots/history.png` — Session history dialog
- `screenshots/confirm.png` — Reset confirmation dialog

</details>

---

## License

MIT © 2026
