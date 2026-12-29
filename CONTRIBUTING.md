# 参与贡献 PaperPulse（Contributing Guide）

欢迎通过 **Issue** 反馈问题、提出新想法，或通过 **Pull Request (PR)** 一起完善 PaperPulse！

## 1. 本地开发环境搭建

要求：Windows 10 / 11 + Python 3.11+（推荐 Python 3.13）。

```powershell
git clone https://github.com/YangShiXin123/PaperPulse.git
cd PaperPulse
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

启动开发版小组件：

```powershell
.\.venv\Scripts\python.exe run_widget.py
```

## 2. 运行测试与冒烟验证

提交 PR 前请确认单元测试与 GUI 冒烟全部通过：

```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe run_widget.py --smoke-test --db "$env:TEMP\paperpulse_smoke.db"
```

## 3. 分支与 Pull Request 流程

1. 点击右上角 **Fork** 到你的账号，或（协作者）从 `main` 拉取新分支：
   ```powershell
   git checkout -b feat/your-feature-name
   ```
2. 完成修改并补充相应单元测试（位于 `tests/test_core.py`）。
3. 提交前务必检查 `git status`，**切勿提交** `user_data/`、`data_dir.json`、任何 API Key 或 `dist/` 大体积安装包。
4. 推送分支并向 `main` 提交 Pull Request，说明改动内容与验证结果；GitHub Actions 会自动运行 Windows 测试流水线。

## 4. 本地打包安装程序

```powershell
powershell -ExecutionPolicy Bypass -File build_installer.ps1
```

发版维护者只需推送形如 `v1.0.1` 的 Git Tag，GitHub Actions 会自动测试、编译安装程序并发布到 GitHub Releases。
