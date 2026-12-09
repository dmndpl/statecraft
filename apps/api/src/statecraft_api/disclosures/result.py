from typing import Never, TypeVar, cast

from returns.result import Failure, Result, Success

Value = TypeVar("Value")
Error = TypeVar("Error")


def success(value: Value) -> Result[Value, Never]:
    # returns types the impossible Failure side of Success as Any.
    return cast(Result[Value, Never], Success(value))


def failure(error: Error) -> Result[Never, Error]:
    # returns types the impossible Success side of Failure as Any.
    return cast(Result[Never, Error], Failure(error))


def variants(result: Result[Value, Error]) -> Success[Value] | Failure[Error]:
    # returns.Result has these variants but is not typed as their union.
    return cast(Success[Value] | Failure[Error], result)
