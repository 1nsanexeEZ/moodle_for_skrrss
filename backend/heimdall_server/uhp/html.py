"""Разбор HTML прошивки UHP: поля форм и ячейки таблиц.

Разметка у модема старая: теги в верхнем регистре, атрибуты без кавычек, незакрытые
`<TD>`/`<TR>`. Стандартный `HTMLParser` с этим справляется, поэтому сторонних зависимостей нет.
"""

from dataclasses import dataclass, field
from html.parser import HTMLParser


@dataclass
class Choice:
    value: str
    label: str


@dataclass
class FormFields:
    """Значения полей всех форм страницы по имени поля.

    Текстовые и скрытые поля — строки, флажки — bool, списки и переключатели — `Choice`.
    Если имя повторяется, остаётся первое значение: так устроены страницы, которые мы читаем.
    """

    values: dict[str, str | bool | Choice] = field(default_factory=dict)

    def text(self, name: str) -> str:
        value = self.values.get(name)
        if not isinstance(value, str):
            raise UhpPageError(f"Нет текстового поля «{name}»")
        return value.strip()

    def integer(self, name: str) -> int:
        raw = self.text(name)
        try:
            return int(raw)
        except ValueError:
            raise UhpPageError(f"Поле «{name}» не число: {raw!r}") from None

    def flag(self, name: str) -> bool:
        value = self.values.get(name)
        # Флажок, который в этом режиме менять нельзя, прошивка отдаёт скрытым полем: например,
        # Demodulator 1 у профиля Star station на CEL-20X 3.8 — <input type=hidden name=df value=1>.
        if isinstance(value, str) and value.strip() in ("0", "1"):
            return value.strip() == "1"
        if not isinstance(value, bool):
            raise UhpPageError(f"Нет флажка «{name}»")
        return value

    def choice(self, name: str) -> Choice | None:
        """Выбранный вариант списка или переключателя; None, если ничего не выбрано."""
        if name not in self.values:
            raise UhpPageError(f"Нет списка «{name}»")
        value = self.values[name]
        return value if isinstance(value, Choice) else None


class UhpPageError(ValueError):
    """Страница модема не похожа на ожидаемую: другая прошивка или не та страница."""


@dataclass
class Cell:
    text: str = ""
    # Флажки внутри ячейки: имя поля → отмечен ли.
    checkboxes: dict[str, bool] = field(default_factory=dict)


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.fields = FormFields()
        self.rows: list[list[Cell]] = []
        self.text_parts: list[str] = []
        self.pre_parts: list[str] = []
        self._cell: Cell | None = None
        self._cell_parts: list[str] = []
        self._colspan = 1
        self._select: str | None = None
        self._option: Choice | None = None
        self._option_selected = False
        self._skip = 0
        self._in_pre = False
        self._radios: set[str] = set()

    # --- ячейки таблиц ---
    def _close_cell(self) -> None:
        if self._cell is None:
            return
        self._cell.text = " ".join("".join(self._cell_parts).split())
        self.rows[-1].append(self._cell)
        # Ячейка на несколько колонок: добавляем пустые, чтобы индексы колонок совпадали.
        self.rows[-1].extend(Cell() for _ in range(self._colspan - 1))
        self._cell = None
        self._cell_parts = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag in ("td", "th", "tr", "br", "p", "div", "h3"):
            # Ячейки и строки разделяем пробелом, иначе «SN: 1SW: …» склеится.
            self.text_parts.append(" ")
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "pre":
            self._in_pre = True
        elif tag == "tr":
            self._close_cell()
            self.rows.append([])
        elif tag in ("td", "th"):
            self._close_cell()
            if not self.rows:
                self.rows.append([])
            self._cell = Cell()
            try:
                self._colspan = max(1, int(attributes.get("colspan") or 1))
            except ValueError:
                self._colspan = 1
        elif tag in ("br", "p", "div") and self._cell is not None:
            self._cell_parts.append(" ")
        elif tag == "input":
            self._input(attributes)
        elif tag == "select":
            self._select = attributes.get("name")
        elif tag == "option" and self._select:
            self._option = Choice(value=attributes.get("value") or "", label="")
            self._option_selected = "selected" in attributes

    def _input(self, attributes: dict[str, str | None]) -> None:
        name = attributes.get("name")
        kind = (attributes.get("type") or "text").lower()
        if not name or kind in ("submit", "button", "file"):
            return
        if kind == "checkbox":
            checked = "checked" in attributes
            self.fields.values.setdefault(name, checked)
            if self._cell is not None:
                self._cell.checkboxes[name] = checked
        elif kind == "radio":
            if name not in self._radios:
                self._radios.add(name)
                self.fields.values.setdefault(name, "")
            if "checked" in attributes:
                self.fields.values[name] = Choice(value=attributes.get("value") or "", label="")
        else:
            self.fields.values.setdefault(name, attributes.get("value") or "")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        elif tag == "pre":
            self._in_pre = False
        elif tag in ("td", "th"):
            self._close_cell()
        elif tag in ("tr", "table"):
            self._close_cell()
        elif tag == "option" and self._option is not None and self._select:
            self._option.label = " ".join(self._option.label.split())
            if self._option_selected:
                self.fields.values[self._select] = self._option
            self._option = None
        elif tag == "select" and self._select:
            # Ничего не выбрано — поле есть, но без значения.
            self.fields.values.setdefault(self._select, "")
            self._select = None

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        if self._option is not None:
            self._option.label += data
            return
        if self._in_pre:
            self.pre_parts.append(data)
        if self._cell is not None:
            self._cell_parts.append(data)
        self.text_parts.append(data)


@dataclass
class ParsedPage:
    fields: FormFields
    rows: list[list[Cell]]
    text: str  # видимый текст одной строкой
    pre: str  # содержимое <PRE> с переводами строк

    def rows_starting_with(self, first_cell: str) -> list[list[Cell]]:
        return [row for row in self.rows if row and row[0].text == first_cell]


def parse_page(html: str) -> ParsedPage:
    parser = _PageParser()
    parser.feed(html)
    parser.close()
    parser._close_cell()
    return ParsedPage(
        fields=parser.fields,
        rows=[row for row in parser.rows if row],
        text=" ".join("".join(parser.text_parts).split()),
        pre="".join(parser.pre_parts).replace("\r\n", "\n"),
    )
