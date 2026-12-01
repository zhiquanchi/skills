# 代码风格、类型注解与 API 设计

适用于：写或改函数、加类型注解、设计异常层级、写日志、选数据容器、组织模块、review 单个文件。

## 1. 类型注解

**公共 API 全注解，含 `-> None`。** 函数、方法、模块级常量的注解是给调用方和类型检查器的契约。缺失就是隐式 `Any`，`strict` 模式下也救不回来。

用现代写法，不要 `typing` 里的旧别名：

```python
❌ from typing import Optional, List, Dict
   def f(x: Optional[List[Dict[str, int]]]) -> Optional[str]: ...

✅ def f(x: list[dict[str, int]] | None) -> str | None: ...
```

PEP 695（**3.12+**，3.11 里会 SyntaxError）：

```python
❌ T = TypeVar("T")
   class Box(Generic[T]): ...
   Json = Union[dict[str, "Json"], list["Json"], str, int, float, bool, None]

✅ class Box[T]: ...
   type Json = dict[str, Json] | list[Json] | str | int | float | bool | None
```

泛型写法的好处是作用域和方差正确，别名可以递归引用且惰性求值。

`Any` 的使用纪律：
- 只出现在与无类型三方库的边界上，并写一句注释说明为什么
- 真的"任意对象"用 `object`，不是 `Any`
- 函数永不返回用 `Never`
- 做穷尽性检查用 `assert_never(x)`，把"漏了一个分支"变成类型错误

`Protocol` vs ABC：
- 想要"接受任何有 `.read()` 的东西"→ `Protocol`，零耦合
- 需要共享实现、强制不变量、运行时 `isinstance` 分派 → ABC
- 注意 `@runtime_checkable` 只校验方法名存在、不校验签名，`isinstance` 结果可能误导；需要运行时保证就用 ABC

`from __future__ import annotations` 只在目标版本 < 3.14 且确实需要前向引用时用。Pydantic、FastAPI、`dataclasses` 做运行时反射会拿到字符串，必须 `get_type_hints()` 解析，容易出意外。3.14 起 PEP 649 默认惰性求值，这个导入可以删了。

## 2. 函数与方法

```python
❌ def add(item, bucket=[]): bucket.append(item); return bucket

✅ def add(item: str, bucket: list[str] | None = None) -> list[str]:
       bucket = [] if bucket is None else bucket
```

**布尔参数必须 keyword-only，或干脆拆函数 / 换成 `Literal` 枚举。** 这是 boolean trap——`f(x, True, False)` 在调用点完全不可读，而且顺序一改就静默出错。

```python
❌ def render(doc, pretty=False, safe=True): ...
   render(d, True, False)

✅ def render(doc, *, mode: Literal["pretty", "compact"] = "pretty",
            validate: bool = True): ...
```

其他约定：
- 可选参数放在 `*` 之后，让调用点自解释
- 参数超过 5 个，引入参数对象（dataclass）
- 早返回（guard clause）代替深缩进；嵌套不超过 4 层，函数不超过 50 行
- 行长团队统一即可：ruff/black 默认 88，也可以用 100。别在同一仓库混用
- 区分"没传"和"显式传 None"用哨兵 `_MISSING = object()`

## 3. 错误处理

**自定义异常层级，带库前缀的基类：**

```python
class MyLibError(Exception):
    """本库所有异常的基类。"""

class ConfigError(MyLibError): ...
class NotFoundError(MyLibError): ...
```

子类名以 `Error` 结尾，不要重复前缀（`foo.FooConfigError` 里的 `Foo` 是冗余的）。调用方可以 `except MyLibError` 一把接住。

**保留因果链：**

```python
❌ try:
       cfg = json.loads(raw)
   except:
       pass

✅ try:
       cfg = json.loads(raw)
   except json.JSONDecodeError as e:
       raise ConfigError(f"invalid config: {path}") from e
```

裸 `except:` 一律禁止；`except Exception` 只允许出现在"重抛"或隔离点（线程/任务最外层）。`from e` 让 traceback 保留原始异常，否则排障时最关键的上下文就没了。

**try 块只包住真正可能抛错的那一两行**，不要把整个函数体裹进去——否则你无法判断异常来自哪里。

**EAFP 优于 LBYL**：`try: d[k] except KeyError` 比 `if k in d` 更快也更不容易 race。

**返回 None 还是抛异常**：判断标准是"缺失是不是正常业务分支，调用方能否安全忽略"。能 → 返回 `None`；静默继续会造成数据损坏 → 抛异常。成熟库的通行做法是成对命名：

```python
def find_user(uid) -> User | None: ...   # 找不到返回 None
def get_user(uid) -> User: ...           # 找不到抛 NotFoundError
```

**其他红线：**
- `assert` 只用于内部不变量，不能承担参数校验或控制流（`python -O` 会删掉所有 assert）
- 库代码禁止 `exit()` / `quit()` / `sys.exit()`；CLI 入口可以 `raise SystemExit(code)`
- 3.11+ 并发扇出失败聚合用 `ExceptionGroup` + `except*`

## 4. 日志

```python
❌ print(f"order {oid} failed: {e}")
   logging.basicConfig(level=logging.INFO)      # 库代码里禁止

✅ logger = logging.getLogger(__name__)
   logger.warning("order failed", extra={"order_id": oid}, exc_info=True)
```

理由：库代码调用 `basicConfig` 或加 handler 会覆盖宿主应用的日志配置，是"集成后日志全乱"的经典成因。

- 模块级 `logger = logging.getLogger(__name__)`，名字自动带层级，调用方可以按模块调级别
- 惰性格式化 `logger.info("user %s", uid)` 而不是 f-string：性能更好，且结构化采集时 `msg` 保持常量模板才能聚合
- 结构化字段走 `extra={...}`，或用 structlog
- 异常只在边界记录一次并附 `exc_info=True`；中间层加 `extra` 上下文后重抛，避免同一个错误刷屏

**脚本和 CLI 入口是例外，而且必须配。** 把 `print` 改成 logger 之后，如果没有任何 handler，INFO 会被直接丢弃、脚本静默无输出——这不是"更规范"，是坏掉了。判据是"这是被 import 的库，还是程序入口"：

```python
def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logger.info("cleaning %s", path)
    return 0
```

库配置日志是污染宿主，入口不配置日志是哑巴。单文件脚本、`__main__`、`[project.scripts]` 指向的 `main()` 里配一次就对。

## 5. 数据容器选型

| 容器 | 运行时校验 | 不可变 | 可作 dict key | 适合 | 不适合 |
|---|---|---|---|---|---|
| `dict` / `TypedDict` | 否（TypedDict 仅静态） | 否 | 否 | JSON/HTTP 原始载荷、渐进式类型化既有 dict | 需要方法、默认值、校验 |
| `NamedTuple` | 否 | 是 | 是 | 轻量元组语义，需要解包和索引，返回多值 | 字段多、演进频繁 |
| `@dataclass` | 否（仅静态） | 配 `frozen=True` | frozen 时可 | 内部领域对象、值对象、配置快照 | 边界输入校验 |
| `pydantic.BaseModel` | 是（转换 + 报错） | `ConfigDict(frozen=True)` | frozen 时可 | 外部输入边界：API 载荷、配置文件、env | 高频创建的热路径（开销大） |
| `Enum` / `StrEnum` | — | 是 | 是 | 有限取值集合的运行时版本 | 需要开放扩展的字符串 |

默认建议：**内部值对象 `@dataclass(frozen=True, slots=True)`，外部输入边界用 pydantic，纯粹的 dict 形状用 `TypedDict`。** 不要把 `BaseModel` 当全栈领域模型用——它在边界上价值最大，在热路径和内部运算里只是开销。

dataclass 的坑：

```python
❌ @dataclass
   class User:
       name: str
       tags: list[str] = []        # 共享可变默认值 + 不可哈希 + 可变字段

✅ @dataclass(frozen=True, slots=True)
   class User:
       name: str
       tags: tuple[str, ...] = ()
```

- `eq=True` 且 `frozen=False` 时 `__hash__` 被置为 `None`，对象不可哈希。要哈希就 frozen
- 参与 `__eq__` 的字段必须不可变；可变或派生字段用 `field(compare=False, repr=False)`
- `slots=True` 在需要动态属性、多继承或旧版 pickle 兼容时关掉

## 6. 模块与命名

- 单下划线表私有，不要用双下划线"更强私有"——名字改写会制造麻烦，而且它不是真私有
- 公共 API 在 `__init__.py` 显式重导出并声明 `__all__`；禁止 `from x import *`
- 对外暴露扁平入口（`import lib; lib.Thing()`），深层命名空间是实现细节

循环导入的根治顺序（从首选到最后手段）：
1. 合并或下沉公共依赖
2. 依赖倒置：把 `Protocol` 放到更底层的 `types.py`，双方只依赖它
3. `if TYPE_CHECKING:` 里导入仅用于注解的模块
4. 函数内局部 import

## 7. 现代语法惯用法

- **`match`** 只用于异构结构的解构或封闭 union 分派，**不要当 switch 用**。简单等值分支用 `if`，字符串映射用 `dict.get`，按类型分派用 `functools.singledispatch`
- **walrus** 只为"避免重复求值"：`while chunk := f.read(8192)`、comprehension 里的过滤条件
- **`pathlib.Path`** 取代 `os.path` 字符串拼接；`Path.read_text(encoding="utf-8")` 顺手解决了忘记关闭文件
- **`zip(..., strict=True)`**（3.10+）：长度不一致时抛错，而不是静默截断
- **`enumerate(x, start=1)`**、`itertools.batched`（3.12+）
- **时间一律 timezone-aware**：`datetime.now(UTC)`，禁止裸 `datetime.now()` 和 `utcnow()`（后者在 3.12+ 已弃用）

## 8. 对照速查

```python
# 身份比较
❌ if s is "ok": ...
✅ if s == "ok": ...

# 与 None 比较
❌ if x == None: ...
✅ if x is None: ...

# 类型判断
❌ if type(x) == int: ...
✅ if isinstance(x, int): ...

# 资源
❌ f = open(p); data = f.read(); f.close()
✅ data = Path(p).read_text(encoding="utf-8")

# 覆盖内置名
❌ list = get_items(); id = 5; type = "a"
✅ items = get_items(); user_id = 5; kind = "a"

# 字符串拼接
❌ s = ""
   for r in rows: s += r.name + ","
✅ s = ",".join(r.name for r in rows)
```

## 9. 文档

- Google 风格 docstring 是主流库默认选择；科学计算栈用 NumPy 风格；已有 Sphinx/reST 生态就沿用。别在一个仓库里混三种
- 已经写进类型注解的东西不要在 docstring 里重复
- 注释解释**为什么**（约束、踩过的坑、外部 bug 链接），不要解释代码在做什么

## 10. 仍有争议的点

- **`from __future__ import annotations`**：Google/Django 还在用，但运行时反射库要额外解析。折中是公共 API 不用、内部模块按需用。
- **行长**：PEP 8 是 79，Google 是 80，ruff/black 默认 88，也有团队用 100–120。事实标准是 88，争论无实质收益。
- **返回 None vs 抛异常**：Requests 的 `response.status_code` 常被批评（忘记检查就静默写坏文件），httpx 同样默认不抛、要显式 `raise_for_status()`。"find 返回 None / get 抛错"成对 API 是通行解法。
- **Pydantic 当领域模型**：一派全栈 BaseModel，一派只在边界用 DTO、内部用 frozen dataclass。后者在热路径和解耦上更稳。
- **注解到哪一层**：全量注解收益递减且拖慢原型；底线是"至少公共 API"。