"""run.py —— 启动入口。

用法：
    python3 backend/run.py                      # 默认读 ../../全栈学习路线
    python3 backend/run.py --vault ~/notes      # 换成你自己的 vault
    python3 backend/run.py --port 8001
"""

import sys
from pathlib import Path

# 让 `from server import main` 能直接工作，不折腾包结构。
# Stage 2 改成正规包（pyproject + 可安装）时，这三行会被删掉 ——
# 那就是 01-W09 工程化与发布要处理的事。
sys.path.insert(0, str(Path(__file__).resolve().parent / "app"))

from server import main  # noqa: E402

if __name__ == "__main__":
    main()
