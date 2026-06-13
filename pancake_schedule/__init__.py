"""Pancake 定时任务插件 — @post_init, @scheduled

提供启动后执行和定时周期执行能力，作为 @function 的扩展。

核心组件:
  - @post_init:    标记函数在启动后立刻执行一次
  - @scheduled:    标记函数按固定间隔或固定时间周期执行

用法:
    @post_init
    @function
    def setup():
        print("启动后执行")

    @scheduled(interval=60)
    @function
    def health_check():
        print("每60秒检查")

    @scheduled(at="14:30")
    @function
    def daily_report():
        print("每天14:30执行")
"""

import asyncio
import logging
import threading
import time
from datetime import datetime, timedelta

from pancake.ovenware import InitAction

logger = logging.getLogger(__name__)


class Main(InitAction):
    """定时任务插件入口"""

    init_order = 99  # 最后加载，确保所有 @function 已注册

    def __init__(self):
        from pancake.registry import export
        from pancake_schedule.decorators import post_init, scheduled

        # 导出装饰器
        export(post_init)
        export(scheduled)

        self._stop_event = threading.Event()
        self._init_tasks = []
        self._scheduled_tasks = []

        logger.info("Schedule 插件已加载")

    def build(self):
        """收集所有 @post_init 和 @scheduled 标记的 Function 实例"""
        from pancake.registry import get_all_classes, get_all_instances, register_instance
        from pancake.base.function import Function

        for name, cls in get_all_classes().items():
            if name == "Function":
                continue
            if not issubclass(cls, Function):
                continue

            is_init = getattr(cls, '_init_mode', False)
            is_scheduled = getattr(cls, '_scheduled', None) is not None

            if not is_init and not is_scheduled:
                continue

            instance = get_all_instances().get(name)
            if instance is None:
                instance = cls()
                register_instance(name, instance)

            if is_init:
                self._init_tasks.append((name, instance))
            if is_scheduled:
                self._scheduled_tasks.append((name, instance))

        if self._init_tasks:
            logger.info(f"发现 {len(self._init_tasks)} 个 @post_init 任务")
        if self._scheduled_tasks:
            logger.info(f"发现 {len(self._scheduled_tasks)} 个 @scheduled 任务")

    def loop_method(self):
        """执行 @post_init 任务，然后运行 @scheduled 定时循环"""
        for name, instance in self._init_tasks:
            try:
                logger.info(f"执行 @post_init: {name}")
                self._call_func(instance.call)
            except Exception as e:
                logger.error(f"@post_init {name} 执行失败: {e}")

        if not self._scheduled_tasks:
            return

        logger.info(f"启动 {len(self._scheduled_tasks)} 个 @scheduled 任务")
        try:
            self._run_scheduled_loop()
        except KeyboardInterrupt:
            pass

    def _call_func(self, func, *args, **kwargs):
        """执行函数，自动处理 sync/async"""
        if asyncio.iscoroutinefunction(func):
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None

            if loop and loop.is_running():
                future = asyncio.run_coroutine_threadsafe(func(*args, **kwargs), loop)
                return future.result(timeout=30)
            else:
                return asyncio.run(func(*args, **kwargs))
        else:
            return func(*args, **kwargs)

    def _run_scheduled_loop(self):
        """定时任务主循环"""
        task_schedule = []
        for name, instance in self._scheduled_tasks:
            cfg = getattr(instance, '_scheduled', {})
            interval = cfg.get("interval")
            at_time = cfg.get("at")

            if interval is not None:
                next_run = time.time()
                task_schedule.append({
                    "name": name,
                    "instance": instance,
                    "mode": "interval",
                    "interval": interval,
                    "next_run": next_run,
                })
            elif at_time is not None:
                hour, minute = map(int, at_time.split(":"))
                now = datetime.now()
                target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if target <= now:
                    target += timedelta(days=1)
                next_run = time.time() + (target - now).total_seconds()
                task_schedule.append({
                    "name": name,
                    "instance": instance,
                    "mode": "at",
                    "interval": 86400,
                    "next_run": next_run,
                })

        while not self._stop_event.is_set():
            task_schedule.sort(key=lambda t: t["next_run"])
            now = time.time()

            for task in task_schedule:
                if task["next_run"] <= now:
                    try:
                        logger.debug(f"执行 @scheduled: {task['name']}")
                        self._call_func(task["instance"].call)
                    except Exception as e:
                        logger.error(f"@scheduled {task['name']} 执行失败: {e}")
                    if task["mode"] == "interval":
                        task["next_run"] = now + task["interval"]
                    else:
                        task["next_run"] += task["interval"]

            if not task_schedule:
                break
            nearest = min(t["next_run"] for t in task_schedule)
            wait = max(0.1, nearest - time.time())
            self._stop_event.wait(wait)

    async def on_stop(self):
        """停止所有定时任务"""
        self._stop_event.set()
        logger.info("所有 @scheduled 任务已停止")


__all__ = ["post_init", "scheduled"]
