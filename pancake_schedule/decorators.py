"""装饰器 — @post_init, @scheduled"""

from datetime import datetime


def post_init(func_cls):
    """@post_init — 标记 @function 创建的类在启动后立刻执行一次

    必须与 @function 组合使用:
        @post_init
        @function
        def my_func():
            ...
    """
    func_cls._init_mode = True
    return func_cls


def scheduled(interval: int = None, at: str = None):
    """@scheduled — 标记 @function 创建的类按计划周期执行

    Args:
        interval: 执行间隔（秒）
        at: 每天执行时间，格式 "HH:MM"

    必须与 @function 组合使用:
        @scheduled(interval=60)
        @function
        def health_check():
            ...

        @scheduled(at="14:30")
        @function
        def daily_report():
            ...
    """
    if interval is None and at is None:
        raise ValueError("@scheduled 必须指定 interval 或 at 参数")
    if interval is not None and at is not None:
        raise ValueError("@scheduled 的 interval 和 at 参数不能同时使用")
    if at is not None:
        try:
            datetime.strptime(at, "%H:%M")
        except ValueError:
            raise ValueError(f"@scheduled(at=...) 时间格式错误，应为 'HH:MM'，收到 '{at}'")

    def decorator(func_cls):
        func_cls._scheduled = {"interval": interval, "at": at}
        return func_cls

    return decorator
