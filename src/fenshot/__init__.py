"""FENShot 内置推理包。

模型来源：fenshot（MIT, SORTINO LABS S.R.L.），权重 chess-tiles-v2.onnx。
原项目将棋盘定位与环境准备放在独立仓库 chess-video-lab；桌面版将
recognize / scan / detect 全部收入本包，避免依赖外部目录与 Node.js。
"""

from .service import recognize_image, model_path

__all__ = ["recognize_image", "model_path"]
