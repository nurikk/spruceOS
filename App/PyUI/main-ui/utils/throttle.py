import time
from collections.abc import Callable
from functools import wraps
from typing import Concatenate, Generic, ParamSpec, TypeVar, overload

T = TypeVar("T")
P = ParamSpec("P")
R = TypeVar("R")


class ThrottledCallable(Generic[P, R]):
    def __init__(self, call: Callable[P, R], refresh: Callable[[], None]) -> None:
        self._call = call
        self._refresh = refresh

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R:
        return self._call(*args, **kwargs)

    def force_refresh(self) -> None:
        self._refresh()


class ThrottledDescriptor(Generic[T, P, R]):
    def __init__(self, func: Callable[Concatenate[T, P], R], seconds: float) -> None:
        self._func = func
        self._seconds = seconds
        self._last_called = 0.0
        self._last_result: list[R] = []
        self._force_refresh = False
        wraps(func)(self)

    def __call__(self, instance: T, /, *args: P.args, **kwargs: P.kwargs) -> R:
        now = time.time()
        if now - self._last_called >= self._seconds or self._force_refresh or not self._last_result:
            self._last_called = now
            self._last_result[:] = [self._func(instance, *args, **kwargs)]
            self._force_refresh = False
        return self._last_result[0]

    @overload
    def __get__(self, instance: None, owner: type[T]) -> "ThrottledDescriptor[T, P, R]": ...

    @overload
    def __get__(self, instance: T, owner: type[T] | None = None) -> ThrottledCallable[P, R]: ...

    def __get__(self, instance: T | None, owner: type[T] | None = None) -> "ThrottledDescriptor[T, P, R] | ThrottledCallable[P, R]":
        if instance is None:
            return self
        return ThrottledCallable(
            lambda *args, **kwargs: self(instance, *args, **kwargs),
            self.force_refresh,
        )

    def force_refresh(self) -> None:
        self._force_refresh = True


def limit_refresh(seconds: float = 15) -> Callable[[Callable[Concatenate[T, P], R]], ThrottledDescriptor[T, P, R]]:
    def decorator(func: Callable[Concatenate[T, P], R]) -> ThrottledDescriptor[T, P, R]:
        return ThrottledDescriptor(func, seconds)

    return decorator



def limit_static_refresh(seconds: float = 15) -> Callable[[Callable[P, R]], ThrottledCallable[P, R]]:
    def decorator(func: Callable[P, R]) -> ThrottledCallable[P, R]:
        last_called = 0.0
        last_result: list[R] = []
        force_refresh = False

        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            nonlocal force_refresh, last_called
            now = time.time()
            if now - last_called >= seconds or force_refresh or not last_result:
                last_called = now
                last_result[:] = [func(*args, **kwargs)]
                force_refresh = False
            return last_result[0]

        def refresh() -> None:
            nonlocal force_refresh
            force_refresh = True

        return ThrottledCallable(wrapper, refresh)

    return decorator
