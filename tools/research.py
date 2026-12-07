"""Research, math, and file generation tools used by Cloud."""

from __future__ import annotations

import ast
import hashlib
import ipaddress
import math
import multiprocessing
import re
import socket
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from requests.adapters import HTTPAdapter
from urllib3 import PoolManager
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.util.connection import create_connection

from .lazy_import import lazy_import
from .web_search import WEB_SEARCH_TOOLS

USER_AGENT = "CloudResearch/1.0 (+local research assistant)"
_robots_cache: dict[str, tuple[float, bool, str]] = {}
_robots_cache_lock = threading.Lock()


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


TOOLS = WEB_SEARCH_TOOLS + [
    {
        "type": "function",
        "function": {
            "name": "symbolic_math",
            "description": "Perform safe symbolic mathematics using SymPy: simplify, factor, expand, differentiate, integrate, solve, or calculate a limit.",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string"},
                    "operation": {
                        "type": "string",
                        "enum": [
                            "simplify",
                            "factor",
                            "expand",
                            "differentiate",
                            "integrate",
                            "solve",
                            "limit",
                        ],
                    },
                    "variable": {"type": "string"},
                    "point": {"type": "string"},
                },
                "required": ["expression", "operation"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "numerical_experiment",
            "description": "Run a bounded, reproducible numerical comparison of two explicit mathematical hypotheses over a parameter range. Supported formulas use x and constants, arithmetic, and sin/cos/exp/log/sqrt. This is a computational experiment, not a physical measurement.",
            "parameters": {
                "type": "object",
                "properties": {
                    "hypothesis_a": {"type": "string"},
                    "hypothesis_b": {"type": "string"},
                    "x_min": {"type": "number"},
                    "x_max": {"type": "number"},
                    "points": {"type": "integer", "minimum": 2, "maximum": 101},
                    "relative_tolerance": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 1,
                    },
                },
                "required": ["hypothesis_a", "hypothesis_b", "x_min", "x_max"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_pdf",
            "description": "Create a downloadable, professionally formatted PDF when the user asks for a PDF or exported document. Supply a clear title and complete Markdown content. Supports headings, bold and italic text, lists, tables, code blocks, links, and common inline LaTeX math.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Short document title."},
                    "content": {
                        "type": "string",
                        "description": "Complete document body in Markdown. Use $...$ or \\(...\\) for inline math and $$...$$ or \\[...\\] for display math.",
                    },
                },
                "required": ["title", "content"],
            },
        },
    },
]


def safe_expression(source: str):
    """Parse a limited arithmetic/function grammar; never eval or sympify arbitrary input."""
    sp = lazy_import("sympy")

    if len(source) > 500:
        raise ValueError("Expression is too long.")
    allowed = {
        "sin": sp.sin,
        "cos": sp.cos,
        "tan": sp.tan,
        "exp": sp.exp,
        "log": sp.log,
        "sqrt": sp.sqrt,
        "abs": sp.Abs,
    }
    tree = ast.parse(source, mode="eval")

    def conv(node):
        if isinstance(node, ast.Expression):
            return conv(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return sp.Number(node.value)
        if isinstance(node, ast.Name):
            if node.id == "pi":
                return sp.pi
            if node.id == "E":
                return sp.E
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,20}", node.id):
                return sp.Symbol(node.id)
            raise ValueError("Invalid symbol.")
        if isinstance(node, ast.BinOp):
            a, b = conv(node.left), conv(node.right)
            if isinstance(node.op, ast.Pow):
                if isinstance(node.right, ast.BinOp) and isinstance(
                    node.right.op, ast.Pow
                ):
                    raise ValueError("Chained exponentiation is not allowed.")  # noqa: TRY004 - invalid expression grammar
                if isinstance(node.right, ast.Constant) and isinstance(
                    node.right.value, (int, float)
                ):
                    if abs(node.right.value) > 100:
                        raise ValueError("Exponent magnitude is limited to 100.")
                else:
                    raise ValueError(  # noqa: TRY004 - invalid expression grammar
                        "Exponents must be numeric constants with magnitude at most 100."
                    )
            funcs = {
                ast.Add: lambda: a + b,
                ast.Sub: lambda: a - b,
                ast.Mult: lambda: a * b,
                ast.Div: lambda: a / b,
                ast.Pow: lambda: a**b,
            }
            if type(node.op) not in funcs:
                raise ValueError("Operator not allowed.")
            return funcs[type(node.op)]()
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            a = conv(node.operand)
            return a if isinstance(node.op, ast.UAdd) else -a
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in allowed
            and not node.keywords
        ):
            return allowed[node.func.id](*(conv(a) for a in node.args))
        raise ValueError("Unsupported or unsafe expression syntax.")

    return conv(tree)


def _symbolic_worker(
    expression: str, variable: str, operation: str, point: str, output
) -> None:
    try:
        sp = lazy_import("sympy")
        expr = safe_expression(expression)
        symbol = sp.Symbol(variable or "x")
        if operation == "simplify":
            result = sp.simplify(expr)
        elif operation == "factor":
            result = sp.factor(expr)
        elif operation == "expand":
            result = sp.expand(expr)
        elif operation == "differentiate":
            result = sp.diff(expr, symbol)
        elif operation == "integrate":
            result = sp.integrate(expr, symbol)
        elif operation == "solve":
            result = sp.solve(expr, symbol)
        elif operation == "limit":
            result = sp.limit(expr, symbol, safe_expression(point or "0"))
        else:
            raise ValueError("Unsupported symbolic math operation.")
        output.put((True, str(result)))
    except Exception as exc:  # noqa: BLE001 - report calculation failure across the process boundary
        output.put((False, f"{type(exc).__name__}: {exc}"))


def run_symbolic_math(args: dict[str, Any], timeout: float = 6.0) -> dict[str, str]:
    """Evaluate restricted SymPy input in a disposable process with a hard timeout."""
    expression = str(args.get("expression", ""))
    operation = str(args.get("operation", ""))
    if operation not in {
        "simplify",
        "factor",
        "expand",
        "differentiate",
        "integrate",
        "solve",
        "limit",
    }:
        raise ValueError("Unsupported symbolic math operation.")
    start_method = (
        "fork" if "fork" in multiprocessing.get_all_start_methods() else "spawn"
    )
    context = multiprocessing.get_context(start_method)
    output = context.Queue(maxsize=1)
    process = context.Process(
        target=_symbolic_worker,
        args=(
            expression,
            str(args.get("variable") or "x"),
            operation,
            str(args.get("point", "0")),
            output,
        ),
    )
    process.start()
    process.join(timeout)
    if process.is_alive():
        process.terminate()
        process.join()
        output.close()
        raise TimeoutError("Symbolic calculation exceeded its 6 second time limit.")
    try:
        ok, result = output.get(timeout=0.5)
    except Exception as exc:
        output.close()
        raise RuntimeError("Symbolic calculation failed without a result.") from exc
    output.close()
    if not ok:
        raise ValueError(result)
    return {"operation": operation, "result": result}


def numerical_experiment(args: dict[str, Any]) -> dict[str, Any]:
    """Compare two restricted formulas over a finite grid; generated code is never executed."""
    sp = lazy_import("sympy")

    low, high = float(args["x_min"]), float(args["x_max"])
    count = max(2, min(int(args.get("points", 21)), 101))
    tolerance = max(0.0, min(float(args.get("relative_tolerance", 0.05)), 1.0))
    if not math.isfinite(low) or not math.isfinite(high) or high <= low:
        raise ValueError("Require finite x_min < x_max.")
    x = sp.Symbol("x")
    expressions = {}
    for key in ("hypothesis_a", "hypothesis_b"):
        formula = safe_expression(str(args[key]))
        if formula.free_symbols - {x}:
            raise ValueError(
                "Hypotheses may use only x; other symbols are unresolved parameters."
            )
        expressions[key] = sp.lambdify(
            x,
            formula,
            modules=[
                {
                    "sin": math.sin,
                    "cos": math.cos,
                    "exp": math.exp,
                    "log": math.log,
                    "sqrt": math.sqrt,
                    "Abs": abs,
                },
                "math",
            ],
        )
    samples = []
    for index in range(count):
        point = low + (high - low) * index / (count - 1)
        values = []
        for key in ("hypothesis_a", "hypothesis_b"):
            # Lambdify receives only the AST-derived SymPy expression and whitelisted functions.
            try:
                value = float(expressions[key](point))
            except (ValueError, ZeroDivisionError, OverflowError):
                value = float("nan")
            values.append(value if math.isfinite(value) else None)
        a, b = values
        difference = abs(a - b) if a is not None and b is not None else None
        scale = max(abs(a), abs(b), 1e-15) if a is not None and b is not None else None
        samples.append(
            {
                "x": point,
                "a": a,
                "b": b,
                "absolute_difference": difference,
                "relative_difference": difference / scale
                if difference is not None
                else None,
            }
        )
    valid = [row for row in samples if row["relative_difference"] is not None]
    agreement = sum(row["relative_difference"] <= tolerance for row in valid)
    return {
        "experiment_type": "computational_parameter_sweep",
        "physical_measurement": False,
        "parameters": {
            "x_min": low,
            "x_max": high,
            "points": count,
            "relative_tolerance": tolerance,
        },
        "hypotheses": {"a": str(args["hypothesis_a"]), "b": str(args["hypothesis_b"])},
        # legacy alias: saved experiment records use this persisted algorithm ID.
        "algorithm": "claudex_grid_compare_v1",
        "algorithm_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "samples": samples,
        "valid_samples": len(valid),
        "invalid_samples": count - len(valid),
        "within_tolerance": agreement,
        "agreement_fraction": agreement / len(valid) if valid else None,
        "max_absolute_difference": max(
            (r["absolute_difference"] for r in valid), default=None
        ),
    }


def _public_address(url: str) -> str:
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("Only absolute HTTP/HTTPS URLs are accepted.")
    if p.username or p.password:
        raise ValueError("URLs containing credentials are blocked.")
    if p.port not in (None, 80, 443):
        raise ValueError("Only standard HTTP/HTTPS ports are allowed.")
    try:
        infos = socket.getaddrinfo(
            p.hostname,
            p.port or (443 if p.scheme == "https" else 80),
            type=socket.SOCK_STREAM,
        )
    except socket.gaierror as exc:
        raise ValueError(f"Hostname lookup failed: {exc}")
    if not infos:
        raise ValueError("Hostname did not resolve.")
    addresses = []
    for item in infos:
        ip = ipaddress.ip_address(item[4][0])
        if not ip.is_global:
            raise ValueError(
                "Private, local, loopback, link-local, and reserved network addresses are blocked."
            )
        addresses.append(str(ip))
    return addresses[0]


def validate_public_url(url: str) -> str:
    _public_address(url)
    return url


class _PinnedHTTPConnection(HTTPConnection):
    def __init__(self, *args: Any, pinned_ip: str, **kwargs: Any):
        self.pinned_ip = pinned_ip
        super().__init__(*args, **kwargs)

    def _new_conn(self):
        return create_connection(
            (self.pinned_ip, self.port),
            self.timeout,
            source_address=self.source_address,
            socket_options=self.socket_options,
        )


class _PinnedHTTPSConnection(HTTPSConnection):
    def __init__(self, *args: Any, pinned_ip: str, **kwargs: Any):
        self.pinned_ip = pinned_ip
        super().__init__(*args, **kwargs)

    def _new_conn(self):
        return create_connection(
            (self.pinned_ip, self.port),
            self.timeout,
            source_address=self.source_address,
            socket_options=self.socket_options,
        )


class _PinnedHTTPPool(HTTPConnectionPool):
    ConnectionCls = _PinnedHTTPConnection

    def __init__(self, *args: Any, pinned_ip: str, **kwargs: Any):
        super().__init__(*args, pinned_ip=pinned_ip, **kwargs)


class _PinnedHTTPSPool(HTTPSConnectionPool):
    ConnectionCls = _PinnedHTTPSConnection

    def __init__(self, *args: Any, pinned_ip: str, **kwargs: Any):
        super().__init__(*args, pinned_ip=pinned_ip, **kwargs)


class _PinnedPoolManager(PoolManager):
    pool_classes_by_scheme: ClassVar[dict[str, type]] = {
        "http": _PinnedHTTPPool,
        "https": _PinnedHTTPSPool,
    }

    def _new_pool(
        self,
        scheme: str,
        host: str,
        port: int,
        request_context: dict[str, Any] | None = None,
    ):
        context = dict(request_context or {})
        context["pinned_ip"] = self.pinned_ip
        return super()._new_pool(scheme, host, port, context)


class _PinnedIPAdapter(HTTPAdapter):
    def __init__(self, pinned_ip: str):
        self.pinned_ip = pinned_ip
        super().__init__(max_retries=0)

    def init_poolmanager(
        self, connections: int, maxsize: int, block: bool = False, **pool_kwargs: Any
    ):
        self.poolmanager = _PinnedPoolManager(
            num_pools=connections, maxsize=maxsize, block=block, **pool_kwargs
        )
        self.poolmanager.pinned_ip = self.pinned_ip


def safe_get(url: str, timeout: int = 18, max_bytes: int = 5_000_000) -> Any:
    requests = lazy_import("requests")

    current = validate_public_url(url)
    for _ in range(5):
        pinned_ip = _public_address(current)
        session = requests.Session()
        session.trust_env = False
        session.mount("http://", _PinnedIPAdapter(pinned_ip))
        session.mount("https://", _PinnedIPAdapter(pinned_ip))
        try:
            response = session.get(
                current,
                headers={
                    "User-Agent": USER_AGENT,
                    "Cache-Control": "no-cache",
                    "Pragma": "no-cache",
                },
                timeout=timeout,
                allow_redirects=False,
                stream=True,
            )
        except Exception:
            session.close()
            raise
        if response.is_redirect or response.is_permanent_redirect:
            location = response.headers.get("Location")
            response.close()
            session.close()
            if not location:
                raise ValueError("Redirect did not include a destination.")
            current = urljoin(current, location)
            validate_public_url(current)
            continue
        try:
            response.raise_for_status()
            content_length = response.headers.get("Content-Length")
            if content_length:
                try:
                    declared_length = int(content_length)
                except ValueError as exc:
                    raise ValueError(
                        "Page returned an invalid Content-Length header."
                    ) from exc
                if declared_length > max_bytes:
                    raise ValueError("Page is larger than the 5 MB fetch limit.")
            chunks, total = [], 0
            for chunk in response.iter_content(65536):
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError("Page exceeded the 5 MB fetch limit.")
                chunks.append(chunk)
            response._content = b"".join(chunks)
            response._content_consumed = True
            return response
        finally:
            response.close()
            session.close()
    raise ValueError("Too many redirects.")


def robots_allowed(url: str) -> tuple[bool, str]:
    requests = lazy_import("requests")

    p = urlparse(url)
    robots_url = f"{p.scheme}://{p.netloc}/robots.txt"
    with _robots_cache_lock:
        cached = _robots_cache.get(robots_url)
        if cached and cached[0] > time.monotonic():
            return cached[1], cached[2]
    try:
        r = safe_get(robots_url, timeout=8, max_bytes=250_000)
        rp = RobotFileParser()
        rp.set_url(robots_url)
        rp.parse(r.text.splitlines())
        allowed = rp.can_fetch(USER_AGENT, url)
        result = (
            allowed,
            "robots.txt permits this URL"
            if allowed
            else "robots.txt disallows this URL",
        )
        with _robots_cache_lock:
            _robots_cache[robots_url] = (time.monotonic() + 600, *result)
        return result
    except requests.HTTPError as exc:
        status = getattr(exc.response, "status_code", 0)
        if 400 <= status < 500:
            result = (
                True,
                f"robots.txt returned HTTP {status}; RFC 9309 treats 4xx as unavailable",
            )
        else:
            result = (False, f"Could not verify robots.txt (HTTP {status or 'error'})")
        with _robots_cache_lock:
            _robots_cache[robots_url] = (time.monotonic() + 600, *result)
        return result
    except Exception as exc:  # noqa: BLE001 - fail closed for all unexpected robots lookup/parser failures
        return False, f"Could not verify robots.txt ({exc})"


def fetch_page(url: str) -> dict[str, Any]:
    validate_public_url(url)
    allowed, policy = robots_allowed(url)
    if not allowed:
        raise PermissionError(policy)
    response = safe_get(url)
    content_type = response.headers.get("Content-Type", "")
    is_pdf = "application/pdf" in content_type.lower() or response.content.startswith(
        b"%PDF-"
    )
    if is_pdf:
        try:
            io = lazy_import("io")
            PdfReader = lazy_import("pypdf").PdfReader

            reader = PdfReader(io.BytesIO(response.content), strict=False)
            page_text = []
            for page in reader.pages[:80]:
                extracted = page.extract_text() or ""
                if extracted:
                    page_text.append(extracted)
            text = "\n".join(page_text)
        except Exception as exc:
            raise ValueError(
                f"Could not extract text from this PDF: {type(exc).__name__}: {exc}"
            ) from exc
        if not text.strip():
            raise ValueError(
                "This PDF has no extractable text; it may be scanned or image-only."
            )
        title = (
            str(reader.metadata.title or response.url)
            if reader.metadata
            else response.url
        )
        metadata = {
            "author": str(reader.metadata.author or "") if reader.metadata else None,
            "published_at": None,
            "canonical_url": response.url,
            "content_type": "application/pdf",
            "page_count": len(reader.pages),
        }
    elif "text/plain" in content_type.lower():
        title, text = response.url, response.text
        metadata = {
            "author": None,
            "published_at": None,
            "canonical_url": response.url,
            "content_type": content_type,
        }
    elif any(t in content_type.lower() for t in ("text/html", "application/xhtml")):
        BeautifulSoup = lazy_import("bs4").BeautifulSoup

        soup = BeautifulSoup(response.text, "html.parser")
        title = soup.title.get_text(" ", strip=True) if soup.title else response.url
        for node in soup(
            ["script", "style", "noscript", "svg", "nav", "footer", "form"]
        ):
            node.decompose()
        text = "\n".join(
            line.strip() for line in soup.get_text("\n").splitlines() if line.strip()
        )
        author = soup.find("meta", attrs={"name": re.compile("author", re.IGNORECASE)})
        published = soup.find(
            "meta",
            attrs={"property": re.compile("article:published_time", re.IGNORECASE)},
        ) or soup.find(
            "meta", attrs={"name": re.compile("datePublished", re.IGNORECASE)}
        )
        canonical = soup.find("link", rel="canonical")
        metadata = {
            "author": author.get("content") if author else None,
            "published_at": published.get("content") if published else None,
            "canonical_url": urljoin(response.url, canonical.get("href"))
            if canonical and canonical.get("href")
            else response.url,
            "content_type": content_type,
        }
    else:
        raise ValueError(
            f"Unsupported content type: {content_type or 'unknown'}. Supported formats are HTML, plain text, and text-based PDF."
        )
    return {
        "title": title,
        "url": response.url,
        "robots": policy,
        **metadata,
        "content": text[:18000],
        "content_truncated": len(text) > 18000,
        "retrieved_at": utc_now(),
    }
