import csv
import sys
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from algorithms.hashmap import MyHashMap
from algorithms.min_heap import MinHeap
from algorithms.segment_tree import SegmentTree

TEMPLATES_DIR = BASE_DIR / "templates"
DATA_DIR = BASE_DIR / "data"

DATA_FILE = DATA_DIR / "grocery_data.csv"

DEFAULT_USER_ID = 1
active_user_id = DEFAULT_USER_ID

hash_map = MyHashMap()
raw_user_records: dict[int, list[dict[str, Any]]] = defaultdict(list)
user_states: dict[int, dict[str, Any]] = {}
available_users: list[int] = []
user_record_counts: dict[int, int] = {}

min_heap = MinHeap()
segment_tree = SegmentTree([])
all_records: list[dict[str, Any]] = []


def get_user_state(user_id: int) -> dict[str, Any]:
    """
    Возвращает или лениво инициализирует изолированное состояние пользователя.

    Для каждого пользователя создаётся персональный набор структур данных:
    - MinHeap: минимальная куча срочных покупок (приоритет по avg_days_between).
    - SegmentTree: дерево отрезков на массиве total_bought покупок пользователя.
    - all_records: список словарей с детальными записями о товарах пользователя.

    Также выводит в консоль этапы жизненного цикла:
    исходные данные -> построение Segment Tree.

    Args:
        user_id (int): Уникальный числовой идентификатор пользователя.

    Returns:
        dict[str, Any]: Словарь с ключами:
            - "all_records": список словарей с полями товаров пользователя,
            - "min_heap": экземпляр MinHeap,
            - "segment_tree": экземпляр SegmentTree.
    """
    if user_id not in user_states:
        user_rows = raw_user_records.get(user_id, [])
        records = [dict(r) for r in user_rows]

        heap = MinHeap()
        for r in records:
            heap.push(r["avg_days_between"], r)

        initial_array = [r["total_bought"] for r in records]
        st = SegmentTree(initial_array)

        user_states[user_id] = {
            "all_records": records,
            "min_heap": heap,
            "segment_tree": st,
        }

        print(f"\n{'='*70}")
        print(f"[SEGMENT TREE] Жизненный цикл для User ID {user_id}:")
        print(f"исходные данные:")
        print(f"  a = {initial_array}")
        print(f"↓")
        print(f"построение Segment Tree:")
        print(f"  Дерево успешно построено для {len(initial_array)} элементов.")
        print(f"  Корень дерева tree[1] (общая сумма): {st.tree[1] if len(st.tree) > 1 else 0}")
        print(f"  Всего узлов в tree: {len(st.tree)}")
        print(f"{'='*70}\n")

    return user_states[user_id]


def load_data() -> None:
    """
    Загружает датасет из CSV-файла и выполняет начальную инициализацию структур данных.

    Выполняемые действия:
    1. Считывает строки из файла `data/grocery_data.csv`.
    2. Заполняет общий каталог товаров `HashMap` с ключом `product_id` за O(1).
    3. Группирует записи по `user_id` в структуру `raw_user_records`.
    4. Формирует список доступных пользователей `available_users` для селектора.
    5. Инициализирует состояние для дефолтного пользователя (`DEFAULT_USER_ID = 1`).

    Returns:
        None
    """
    global hash_map, raw_user_records, user_states, available_users, user_record_counts
    global min_heap, segment_tree, all_records, active_user_id

    hash_map = MyHashMap()
    raw_user_records = defaultdict(list)
    user_states = {}
    user_record_counts = {}

    if not DATA_FILE.exists():
        available_users = [DEFAULT_USER_ID]
        min_heap = MinHeap()
        segment_tree = SegmentTree([])
        all_records = []
        return

    with DATA_FILE.open(mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            record = {
                "record_id": int(row["record_id"]),
                "user_id": int(row["user_id"]),
                "product_id": int(row["product_id"]),
                "product_name": row["product_name"],
                "department": row["department"],
                "total_bought": int(row["total_bought"]),
                "avg_days_between": round(float(row["avg_days_between"]), 2),
            }

            hash_map.put(record["product_id"], record)

            uid = record["user_id"]
            raw_user_records[uid].append(record)

    all_user_ids = sorted(raw_user_records.keys())
    user_record_counts = {uid: len(raw_user_records[uid]) for uid in all_user_ids}

    top_users = [uid for uid in all_user_ids if uid <= 25]
    if not top_users:
        top_users = all_user_ids[:25]
    available_users = top_users

    default_state = get_user_state(DEFAULT_USER_ID)
    min_heap = default_state["min_heap"]
    segment_tree = default_state["segment_tree"]
    all_records = default_state["all_records"]


load_data()


def get_available_users_for_id(uid: int) -> list[int]:
    """
    Формирует список доступных идентификаторов пользователей для селектора в шапке.

    Гарантирует, что если текущий активный пользователь (uid) отсутствует
    в предварительном списке первых пользователей, он будет добавлен в список.

    Args:
        uid (int): Идентификатор текущего выбранного пользователя.

    Returns:
        list[int]: Отсортированный список ID пользователей для элемента <select>.
    """
    users = list(available_users)
    if uid not in users and uid in raw_user_records:
        users = sorted(users + [uid])
    return users


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Асинхронный контекстный менеджер управления жизненным циклом приложения FastAPI.

    Вызывается при старте и завершении работы сервера:
    - При старте: проверяет актуальность данных в памяти и при необходимости вызывает `load_data()`.
    - При завершении: освобождает выделенные ресурсы.

    Args:
        app (FastAPI): Экземпляр веб-приложения FastAPI.
    """
    if len(raw_user_records) == 0:
        load_data()
    yield


app = FastAPI(
    title="SmartPantry API",
    lifespan=lifespan,
)

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def render_template(
    request: Request,
    template_name: str,
    context: dict[str, Any],
    status_code: int = 200,
) -> HTMLResponse:
    """
    Универсальный рендерер шаблонов Jinja2, совместимый со всеми версиями Starlette / FastAPI.

    В зависимости от версии библиотеки вызывает `TemplateResponse` с именованным
    параметром `request` (Starlette 0.38+) либо позиционными аргументами.

    Args:
        request (Request): Объект входящего HTTP-запроса Starlette/FastAPI.
        template_name (str): Имя файла HTML-шаблона в директории `templates`.
        context (dict[str, Any]): Словарь переменных для интерполяции в шаблоне Jinja2.
        status_code (int, optional): HTTP-код ответа. По умолчанию 200 (OK).

    Returns:
        HTMLResponse: Сгенерированный HTML-ответ с кодом статуса и заголовками.
    """
    full_context = dict(context)
    full_context["request"] = request
    try:
        return templates.TemplateResponse(
            request=request,
            name=template_name,
            context=full_context,
            status_code=status_code,
        )
    except TypeError:
        return templates.TemplateResponse(
            template_name,
            full_context,
            status_code=status_code,
        )


@app.get("/", response_class=HTMLResponse)
async def index(request: Request, user_id: int | None = Query(default=None)):
    """
    Обработчик GET / — главная страница аналитического дашборда SmartPantry.

    Отображает:
    - Селектор переключения пользователя в навигационной панели.
    - Карточку 1: Топ-3 срочных покупок из кучи MinHeap.
    - Карточку 2: Поиск товара по product_id через HashMap за O(1).
    - Карточку 3: Диапазонную аналитику Segment Tree (запрос суммы на отрезке и точечное обновление).
    - Нижнюю таблицу всех покупок активного пользователя с нумерацией строк от 0.

    Args:
        request (Request): Объект HTTP-запроса.
        user_id (int | None, optional): Идентификатор пользователя для переключения активного профиля.

    Returns:
        HTMLResponse: Отрендеренная HTML-страница index.html.
    """
    global active_user_id, min_heap, segment_tree, all_records

    if user_id is not None and user_id in raw_user_records and user_id != active_user_id:
        active_user_id = user_id
        print(f"[КОНСОЛЬ] Переключение на User ID: {active_user_id}")

    state = get_user_state(active_user_id)
    min_heap = state["min_heap"]
    segment_tree = state["segment_tree"]
    all_records = state["all_records"]

    return render_template(
        request,
        "index.html",
        {
            "current_user_id": active_user_id,
            "available_users": get_available_users_for_id(active_user_id),
            "user_record_counts": user_record_counts,
            "top_3_urgent": state["min_heap"].get_top_k(3),
            "all_records": state["all_records"],
            "search_query_id": None,
            "search_result": None,
            "search_error": None,
            "segment_query_result": None,
            "segment_update_message": None,
        },
    )


@app.post("/search", response_class=HTMLResponse)
async def search_product(
    request: Request,
    product_id: int = Form(...),
    user_id: int | None = Form(default=None),
):
    """
    Обработчик POST /search — поиск товара по product_id в хеш-таблице за O(1).

    Вызывает метод `hash_map.get(product_id)`. При успешном поиске отображает
    название, отдел, количество покупок и средний интервал дней.
    Результат также логируется в консоль сервера.

    Args:
        request (Request): Объект HTTP-запроса.
        product_id (int): Идентификатор искомого продукта из формы.
        user_id (int | None, optional): Идентификатор текущего пользователя для сохранения состояния.

    Returns:
        HTMLResponse: Страница дашборда с карточкой найденного товара или сообщением об ошибке.
    """
    global active_user_id, min_heap, segment_tree, all_records

    if user_id is not None and user_id in raw_user_records:
        active_user_id = user_id

    state = get_user_state(active_user_id)
    min_heap = state["min_heap"]
    segment_tree = state["segment_tree"]
    all_records = state["all_records"]

    product = hash_map.get(product_id)
    search_error = None
    if product is None:
        search_error = f"Товар с product_id={product_id} не найден."
        print(f"[HASHMAP] Поиск product_id={product_id}: НЕ НАЙДЕН")
    else:
        print(f"[HASHMAP] Поиск product_id={product_id} за O(1): НАЙДЕН '{product['product_name']}' (отдел: {product['department']}, куплено: {product['total_bought']})")

    return render_template(
        request,
        "index.html",
        {
            "current_user_id": active_user_id,
            "available_users": get_available_users_for_id(active_user_id),
            "user_record_counts": user_record_counts,
            "top_3_urgent": state["min_heap"].get_top_k(3),
            "all_records": state["all_records"],
            "search_query_id": product_id,
            "search_result": product,
            "search_error": search_error,
            "segment_query_result": None,
            "segment_update_message": None,
        },
    )


@app.get("/search")
async def search_redirect(user_id: int | None = Query(default=None)):
    """
    Обработчик GET /search — перенаправление на главную страницу дашборда.

    Предотвращает ошибки при прямом обращении методом GET или обновлении страницы.

    Args:
        user_id (int | None, optional): Идентификатор пользователя для сохранения контекста.

    Returns:
        RedirectResponse: Редирект на '/?user_id={uid}' с HTTP-кодом 303 (See Other).
    """
    uid = user_id or active_user_id
    return RedirectResponse(url=f"/?user_id={uid}", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/restock-buy")
async def restock_buy(user_id: int | None = Form(default=None)):
    """
    Обработчик POST /restock-buy — покупка наиболее срочного товара из кучи MinHeap.

    Вызывает метод `pop_min()` у структуры MinHeap выбранного пользователя,
    извлекая товар с минимальным `avg_days_between` за время O(log K).
    Выводит информацию о купленном товаре в консоль и выполняет редирект на главную.

    Args:
        user_id (int | None, optional): Идентификатор пользователя, совершающего покупку.

    Returns:
        RedirectResponse: Редирект на '/?user_id={uid}' с кодом 303 (See Other).
    """
    global active_user_id

    if user_id is not None and user_id in raw_user_records:
        active_user_id = user_id

    state = get_user_state(active_user_id)
    popped = state["min_heap"].pop_min()
    if popped:
        print(f"[MIN-HEAP] Покупка (pop_min) для User ID {active_user_id}: извлечён '{popped[1]['product_name']}' (приоритет: {popped[0]} дн.). Осталось в куче: {len(state['min_heap'])}")

    return RedirectResponse(url=f"/?user_id={active_user_id}", status_code=status.HTTP_303_SEE_OTHER)


@app.get("/restock-buy")
async def restock_buy_redirect(user_id: int | None = Query(default=None)):
    """
    Обработчик GET /restock-buy — перенаправление на главную страницу.

    Исключает повторные нежелательные списания товаров при обновлении страницы в браузере.

    Args:
        user_id (int | None, optional): Идентификатор пользователя для сохранения контекста.

    Returns:
        RedirectResponse: Редирект на '/?user_id={uid}' с кодом 303 (See Other).
    """
    uid = user_id or active_user_id
    return RedirectResponse(url=f"/?user_id={uid}", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/segment-query", response_class=HTMLResponse)
async def segment_query(
    request: Request,
    l: int = Form(...),
    r: int = Form(...),
    user_id: int | None = Form(default=None),
):
    """
    Обработчик POST /segment-query — вычисление суммы покупок на диапазоне [L, R] за O(log N).

    Вызывает метод `SegmentTree.query(l, r)`.
    Выводит в консоль этап жизненного цикла (отрезок, элементы диапазона, формулу и сумму).
    Результат или сообщение об ошибке отображается в карточке Segment Tree.

    Args:
        request (Request): Объект HTTP-запроса.
        l (int): Левая граница запрашиваемого отрезка (0-индексация, 0 <= l <= r).
        r (int): Правая граница отрезка (r < N).
        user_id (int | None, optional): Идентификатор пользователя.

    Returns:
        HTMLResponse: Страница дашборда с результатом вычисления суммы отрезка.
    """
    global active_user_id, min_heap, segment_tree, all_records

    if user_id is not None and user_id in raw_user_records:
        active_user_id = user_id

    state = get_user_state(active_user_id)
    min_heap = state["min_heap"]
    segment_tree = state["segment_tree"]
    all_records = state["all_records"]

    query_result = {}
    try:
        sum_val = state["segment_tree"].query(l, r)
        elements = state["segment_tree"].a[l : r + 1]
        query_result = {
            "success": True,
            "l": l,
            "r": r,
            "sum": sum_val,
        }

        print(f"\n{'-'*70}")
        print(f"[SEGMENT TREE] RANGE QUERY для User ID {active_user_id}:")
        print(f"↓")
        print(f"range query:")
        print(f"  Отрезок: [{l}, {r}]")
        print(f"  Элементы диапазона a[{l}:{r+1}]: {elements}")
        print(f"  Формула: {' + '.join(map(str, elements))} = {sum_val}")
        print(f"  Результат вызова SegmentTree.query({l}, {r}) = {sum_val}")
        print(f"{'-'*70}\n")
    except Exception as e:
        query_result = {
            "success": False,
            "error": f"Ошибка запроса: {e}",
        }
        print(f"[SEGMENT TREE] Ошибка range query: {e}")

    return render_template(
        request,
        "index.html",
        {
            "current_user_id": active_user_id,
            "available_users": get_available_users_for_id(active_user_id),
            "user_record_counts": user_record_counts,
            "top_3_urgent": state["min_heap"].get_top_k(3),
            "all_records": state["all_records"],
            "search_query_id": None,
            "search_result": None,
            "search_error": None,
            "segment_query_result": query_result,
            "segment_update_message": None,
        },
    )


@app.get("/segment-query")
async def segment_query_redirect(user_id: int | None = Query(default=None)):
    """
    Обработчик GET /segment-query — перенаправление на главную страницу дашборда.

    Args:
        user_id (int | None, optional): Идентификатор пользователя для сохранения контекста.

    Returns:
        RedirectResponse: Редирект на '/?user_id={uid}' с кодом 303 (See Other).
    """
    uid = user_id or active_user_id
    return RedirectResponse(url=f"/?user_id={uid}", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/segment-update", response_class=HTMLResponse)
async def segment_update(
    request: Request,
    pos: int = Form(...),
    value: int = Form(...),
    user_id: int | None = Form(default=None),
):
    """
    Обработчик POST /segment-update — точечное обновление значения в дереве отрезков за O(log N).

    Вызывает метод `SegmentTree.update(pos, value)`.
    Синхронно обновляет значение `total_bought` в таблице `all_records[pos]`.
    Выводит в консоль этап жизненного цикла update (индекс, старое -> новое значение, новая сумма).
    Результат операции отображается в alert-блоке на дашборде.

    Args:
        request (Request): Объект HTTP-запроса.
        pos (int): Индекс обновляемой ячейки (0 <= pos < N).
        value (int): Новое целочисленное значение total_bought.
        user_id (int | None, optional): Идентификатор активного пользователя.

    Returns:
        HTMLResponse: Страница дашборда с обновленной таблицей и уведомлением об успешном обновлении.
    """
    global active_user_id, min_heap, segment_tree, all_records

    if user_id is not None and user_id in raw_user_records:
        active_user_id = user_id

    state = get_user_state(active_user_id)
    min_heap = state["min_heap"]
    segment_tree = state["segment_tree"]
    all_records = state["all_records"]

    update_result = {}
    try:
        old_val = state["all_records"][pos]["total_bought"] if 0 <= pos < len(state["all_records"]) else None
        state["segment_tree"].update(pos, value)
        if 0 <= pos < len(state["all_records"]):
            state["all_records"][pos]["total_bought"] = value

        print(f"\n{'-'*70}")
        print(f"[SEGMENT TREE] UPDATE для User ID {active_user_id}:")
        print(f"↓")
        print(f"update:")
        print(f"  Индекс: pos = {pos}")
        print(f"  Изменение: было {old_val} ➔ стало {value}")
        print(f"  Обновлённый массив a: {state['segment_tree'].a}")
        print(f"  Новая сумма в корне дерева tree[1]: {state['segment_tree'].tree[1]}")
        print(f"{'-'*70}\n")

        update_result = {
            "success": True,
            "msg": f"Значение ячейки с индексом {pos} успешно обновлено на {value}!",
        }
    except Exception as e:
        update_result = {
            "success": False,
            "msg": f"Ошибка обновления: {e}",
        }
        print(f"[SEGMENT TREE] Ошибка update: {e}")

    return render_template(
        request,
        "index.html",
        {
            "current_user_id": active_user_id,
            "available_users": get_available_users_for_id(active_user_id),
            "user_record_counts": user_record_counts,
            "top_3_urgent": state["min_heap"].get_top_k(3),
            "all_records": state["all_records"],
            "search_query_id": None,
            "search_result": None,
            "search_error": None,
            "segment_query_result": None,
            "segment_update_message": update_result,
        },
    )


@app.get("/segment-update")
async def segment_update_redirect(user_id: int | None = Query(default=None)):
    """
    Обработчик GET /segment-update — перенаправление на главную страницу дашборда.

    Args:
        user_id (int | None, optional): Идентификатор пользователя для сохранения контекста.

    Returns:
        RedirectResponse: Редирект на '/?user_id={uid}' с кодом 303 (See Other).
    """
    uid = user_id or active_user_id
    return RedirectResponse(url=f"/?user_id={uid}", status_code=status.HTTP_303_SEE_OTHER)

