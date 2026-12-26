"""The dark look of the program. Two variants: "glass" (Dark SaaS Glass) and "pro" (Dark SaaS Professional)."""
from dataclasses import dataclass

from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPalette, QRadialGradient
from PySide6.QtWidgets import QApplication, QDialog, QWidget

CURRENT = "glass"


@dataclass(frozen=True)
class Theme:
    top: str            # window background, top and bottom
    bottom: str
    glows: tuple        # (x, y, radius, colour, alpha) as parts of the window
    dialog: str
    card: str           # panels
    card_edge: str
    control: str        # quiet buttons and fields
    control_hover: str
    edge: str
    text: str
    muted: str
    accent: str         # main button and the selected tab
    accent_hover: str
    selection: str
    radius: int
    card_radius: int


THEMES = {
    "glass": Theme(
        top="#0a0d1f", bottom="#131a36",
        glows=((0.88, 0.0, 0.55, "#8b5cf6", 110), (0.05, 1.0, 0.6, "#06b6d4", 80), (0.45, 0.55, 0.5, "#4f46e5", 45)),
        dialog="#111632",
        card="rgba(255,255,255,0.055)", card_edge="rgba(255,255,255,0.13)",
        control="rgba(255,255,255,0.08)", control_hover="rgba(255,255,255,0.16)", edge="rgba(255,255,255,0.18)",
        text="#eef0ff", muted="#a6abd1",
        accent="qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #8b5cf6, stop:1 #22b8d6)",
        accent_hover="qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #9d75fa, stop:1 #38cbe8)",
        selection="rgba(139,92,246,0.28)", radius=16, card_radius=22),
    "pro": Theme(
        top="#0f1520", bottom="#0f1520", glows=(),
        dialog="#141b27",
        card="#171f2e", card_edge="#273246",
        control="#1f2a3c", control_hover="#2a374e", edge="#334157",
        text="#e6eaf2", muted="#93a0b8",
        accent="#3b72f6", accent_hover="#5687f8",
        selection="#1e3358", radius=7, card_radius=10),
}

TONES = {"keep": "#34d399", "maybe": "#fbbf24", "skip": "#fb7185"}


def stylesheet(t: Theme) -> str:
    return f"""
    QWidget {{ color: {t.text}; font-size: 14px; }}
    QDialog, QMessageBox {{ background: {t.dialog}; }}
    QLabel, QCheckBox {{ background: transparent; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; border: 2px solid {t.muted}; border-radius: 5px; }}
    QCheckBox::indicator:checked {{ background: {t.accent}; border-color: {t.text}; }}
    QLabel#title {{ font-size: 24px; font-weight: 700; }}
    QLabel#muted {{ color: {t.muted}; }}
    QStatusBar {{ background: {t.bottom}; color: {t.muted}; }}
    QStatusBar::item {{ border: none; }}
    QFrame#card {{ background: {t.card}; border: 1px solid {t.card_edge}; border-radius: {t.card_radius}px; }}
    QPushButton, QComboBox {{ background: {t.control}; border: 1px solid {t.edge}; border-radius: {t.radius}px;
        padding: 8px 18px; min-height: 20px; }}
    QComboBox::drop-down {{ border: none; width: 26px; }}
    QPushButton:hover, QComboBox:hover {{ background: {t.control_hover}; }}
    QPushButton:disabled {{ color: {t.muted}; background: transparent; }}
    QPushButton#primary {{ background: {t.accent}; border: 1px solid transparent; color: white; font-weight: 700; padding: 9px 24px; }}
    QPushButton#primary:hover {{ background: {t.accent_hover}; }}
    QPushButton#primary:disabled {{ background: {t.control}; color: {t.muted}; }}
    QPushButton#keep {{ color: {TONES["keep"]}; font-weight: 700; }}
    QPushButton#maybe {{ color: {TONES["maybe"]}; font-weight: 700; }}
    QPushButton#skip {{ color: {TONES["skip"]}; font-weight: 700; }}
    QComboBox QAbstractItemView {{ background: {t.dialog}; selection-background-color: {t.selection}; }}
    QLineEdit {{ background: {t.control}; border: 1px solid {t.edge}; border-radius: {t.radius}px; padding: 7px 14px; }}
    QTabBar {{ background: transparent; }}
    QTabBar::tab {{ background: {t.control}; border: 1px solid {t.card_edge}; border-radius: {t.radius}px;
        padding: 7px 18px; min-height: 20px; margin: 2px 4px; color: {t.muted}; }}
    QTabBar::tab:selected {{ background: {t.accent}; color: white; font-weight: 700; }}
    QListWidget {{ background: transparent; border: none; outline: 0; }}
    QListWidget::item {{ border: 1px solid transparent; border-radius: {t.card_radius - 6}px; padding: 4px; }}
    QListWidget::item:hover {{ background: {t.control}; }}
    QListWidget::item:selected {{ background: {t.selection}; border: 1px solid {t.edge}; color: {t.text}; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; }}
    QScrollBar::handle:vertical {{ background: {t.edge}; border-radius: 5px; min-height: 40px; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; height: 0; }}
    QProgressBar {{ background: {t.control}; border: none; border-radius: 3px; max-height: 6px; }}
    QProgressBar::chunk {{ background: {t.accent}; border-radius: 3px; }}
    QToolTip {{ background: {t.dialog}; color: {t.text}; border: 1px solid {t.edge}; }}
    """


def apply(app: QApplication, name: str = CURRENT):
    global CURRENT
    CURRENT = name
    theme = THEMES[name]
    app.setStyle("Fusion")
    palette = QPalette()
    for role, colour in ((QPalette.ColorRole.Window, theme.dialog), (QPalette.ColorRole.Base, theme.dialog),
                         (QPalette.ColorRole.AlternateBase, theme.top), (QPalette.ColorRole.Button, theme.dialog),
                         (QPalette.ColorRole.Text, theme.text), (QPalette.ColorRole.WindowText, theme.text),
                         (QPalette.ColorRole.ButtonText, theme.text), (QPalette.ColorRole.PlaceholderText, theme.muted)):
        palette.setColor(role, QColor(colour))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet(theme))


def paint_backdrop(widget: QWidget):
    """The window background; the glass variant has soft coloured light behind the panels."""
    theme = THEMES[CURRENT]
    painter = QPainter(widget)
    gradient = QLinearGradient(0, 0, 0, widget.height())
    gradient.setColorAt(0, QColor(theme.top))
    gradient.setColorAt(1, QColor(theme.bottom))
    painter.fillRect(widget.rect(), gradient)
    for x, y, radius, colour, alpha in theme.glows:
        glow = QRadialGradient(x * widget.width(), y * widget.height(), radius * widget.width())
        inner, outer = QColor(colour), QColor(colour)
        inner.setAlpha(alpha)
        outer.setAlpha(0)
        glow.setColorAt(0, inner)
        glow.setColorAt(1, outer)
        painter.fillRect(widget.rect(), glow)


class Backdrop(QWidget):
    def paintEvent(self, event):
        paint_backdrop(self)


class GlassDialog(QDialog):
    def paintEvent(self, event):
        paint_backdrop(self)
