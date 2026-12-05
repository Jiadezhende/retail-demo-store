"""连续性的两种形态：独立触发，以及并入正式运行后只观察。

- 独立触发（fixed 模式）：评测层调用 ``cli scale`` 制造一次副本增减，再由
  ``cli observe`` 记录事件；scale 的触发消息从它自己的 JSON 原样并入
  ``events``，只搬运、不生成内容。
- 并入自研控制器正式运行（autoscaler 模式）：只观察，触发来自控制器，评测
  层不得手动伸缩，也不直接改副本。

连续性只按窗口与触发时刻归因，不做逐请求推断。

TODO(D): 实现 run_isolated / analyze；触发时刻与窗口边界都从 records 读取。
"""
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from threading import Event


def run_isolated(
    *,
    experiment_id: str,
    service: str,
    target_replicas: int,
    output_dir: Path,
    stop_event: Event,
) -> Mapping[str, object]:
    """fixed 模式下制造一次副本增减，并记录对应事件（骨架不调用 CLI）。

    TODO(D): 先确认 fixed 模式且无控制器在跑，再经
    ``cli scale --service <名> --replicas <n>`` 调整一次，由 ``cli observe``
    记录事件；触发消息从 scale 的 JSON 读出后并入 events，不直接改副本。
    """
    raise NotImplementedError("TODO(D): 实现 continuity.run_isolated")


def analyze(
    records_dir: Path,
    *,
    trigger_at: datetime | None = None,
) -> Mapping[str, object]:
    """读 records，按窗口与触发时刻对齐，输出归因结果（骨架不读文件）。

    ``trigger_at`` 为空时从 events 记录中取触发时刻；只比较触发前后的窗口，
    不推断单条请求。

    TODO(D): 对齐 load / cluster / events 三类记录，标记不完整窗口。
    """
    raise NotImplementedError("TODO(D): 实现 continuity.analyze")
