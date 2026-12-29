"""日本語の文章を、検査と検索に使える形へ分ける。辞書は同梱の小さなものだけ。"""
from .kana import hira, numbers, quantity  # noqa: F401
from .polarity import polarity  # noqa: F401
from .text import Page, Piece  # noqa: F401
