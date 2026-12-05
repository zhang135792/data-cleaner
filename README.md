# data-cleaner

## 快速开始

```Windows/PowerShell
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip 
pip install -r requirements.txt
python app.py
```
> 若 PowerShell 提示“在此系统上禁止运行脚本”，在当前窗口执行
> `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`
> 后重新激活（只影响本窗口，不改系统策略）。
> 注意：不要改用 `.venv\Scripts\activate.bat`，PowerShell 下它不会生效。