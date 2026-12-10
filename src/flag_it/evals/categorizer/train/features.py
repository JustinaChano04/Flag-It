"""Features for the trained categorizer. v0: the original columns only (decisions.md 2026-12-03).

Optional blocks, each off by default and switched on by name:
- `merchant_text`: character 2-4-grams of the full merchant name. `merchant_norm` keeps two words
  ("CLEAR CREEK GOLF CARS" -> "CLEAR CREEK"); this block sees the words it drops and lets a new
  merchant share n-grams with known ones ("DIGI KEY" / "DIGIKEY").
- `merchant_words`: whole words of the full merchant name ("GOLF", "SCIENTIFIC", "HOTEL"), so a new
  merchant shares words that say what it sells with known merchants.
- `item_text`: character 2-4-grams of the item text, with format words (`PCE`, `EA`,
  `GENERAL PURCHASE`) removed. Item text is cut at 50 characters and AMAZON's is a product title cut
  mid-word ("ICE MACHI"), so a whole-word vocabulary misses most product words; n-grams still match
  "MACHI" to "MACHINE".

Everything learned (merchant buckets, MCC levels, the TF-IDF vocabularies) is fit on training rows
only. These features use only the row itself; features that read history must use earlier rows only.
"""

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

from flag_it.intake.normalize import split_processor

RARE = "__rare__"
BLOCKS = ("merchant_text", "merchant_words", "item_text")


def merchant_text(merchant: str) -> str:
    """The full merchant name without processor prefix, digits or punctuation, upper case."""
    _, name = split_processor(str(merchant))
    return " ".join(re.sub(r"[^A-Z& ]", " ", name).split())


def item_text(item: str, stop: tuple[str, ...] = ()) -> str:
    """The item text upper case, letters only, without the phrases and words in `stop`."""
    text = " ".join(re.sub(r"[^A-Z ]", " ", str(item).upper()).split())
    for phrase in sorted((s.upper() for s in stop), key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(phrase)}\b", " ", text)
    return " ".join(text.split())


@dataclass
class Features:
    min_merchant_count: int = 5
    max_terms: int = 300
    merchant_text: bool = False
    merchant_char_terms: int = 500
    merchant_words: bool = False
    merchant_word_terms: int = 300
    item_text: bool = False
    item_char_terms: int = 1000
    item_stop: tuple[str, ...] = ()
    merchants: list[str] = field(default_factory=list)
    mccs: list[str] = field(default_factory=list)
    tfidf: TfidfVectorizer | None = None
    mchr: TfidfVectorizer | None = None
    mword: TfidfVectorizer | None = None
    ichr: TfidfVectorizer | None = None

    @property
    def blocks(self) -> list[str]:
        return [b for b in BLOCKS if getattr(self, b)]

    def fit(self, train: pd.DataFrame) -> "Features":
        counts = train["merchant_norm"].value_counts()
        self.merchants = sorted(counts[counts >= self.min_merchant_count].index) + [RARE]
        self.mccs = sorted(train["MCC_DESCRIPTION"].astype(str).unique()) + [RARE]
        self.tfidf = TfidfVectorizer(
            token_pattern=r"(?u)\b[A-Za-z][A-Za-z]+\b",
            lowercase=True,
            min_df=3,
            max_features=self.max_terms,
            sublinear_tf=True,
        ).fit(train["ITEM_DESCR"].fillna("").astype(str))
        if self.merchant_text:
            self.mchr = TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(2, 4),
                lowercase=False,
                min_df=3,
                max_features=self.merchant_char_terms,
                sublinear_tf=True,
            ).fit([merchant_text(m) for m in train["MERCHANT"]])
        if self.merchant_words:
            self.mword = TfidfVectorizer(
                token_pattern=r"\b[A-Z][A-Z]+\b",
                lowercase=False,
                min_df=3,
                max_features=self.merchant_word_terms,
                sublinear_tf=True,
            ).fit([merchant_text(m) for m in train["MERCHANT"]])
        if self.item_text:
            self.ichr = TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(2, 4),
                lowercase=False,
                min_df=3,
                max_features=self.item_char_terms,
                sublinear_tf=True,
            ).fit(self._items(train))
        return self

    def _items(self, rows: pd.DataFrame) -> list[str]:
        return [item_text(i, self.item_stop) for i in rows["ITEM_DESCR"].fillna("")]

    def _item_names(self) -> list[str]:
        return [f"item_{t}" for t in self.tfidf.get_feature_names_out()]

    def _mchr_names(self) -> list[str]:
        if not self.merchant_text:
            return []
        # char_wb pads words with spaces; "_" marks a word edge in the column name
        return [f"mchr_{g.replace(' ', '_')}" for g in self.mchr.get_feature_names_out()]

    def _mword_names(self) -> list[str]:
        if not self.merchant_words:
            return []
        return [f"mword_{w}" for w in self.mword.get_feature_names_out()]

    def _ichr_names(self) -> list[str]:
        if not self.item_text:
            return []
        return [f"ichr_{g.replace(' ', '_')}" for g in self.ichr.get_feature_names_out()]

    @property
    def names(self) -> list[str]:
        return (
            ["mcc", "merchant", "amount"]
            + self._item_names()
            + self._mchr_names()
            + self._mword_names()
            + self._ichr_names()
        )

    @staticmethod
    def _block(
        vectorizer: TfidfVectorizer, texts: list[str], names: list[str], index
    ) -> pd.DataFrame:
        matrix = vectorizer.transform(texts).toarray()
        return pd.DataFrame(matrix, columns=names, index=index, dtype=np.float32)

    def transform(self, rows: pd.DataFrame) -> pd.DataFrame:
        known_m, known_c = set(self.merchants), set(self.mccs)
        merchant = [m if m in known_m else RARE for m in rows["merchant_norm"]]
        mcc = [c if c in known_c else RARE for c in rows["MCC_DESCRIPTION"].astype(str)]
        items = rows["ITEM_DESCR"].fillna("").astype(str).tolist()
        parts = [self._block(self.tfidf, items, self._item_names(), rows.index)]
        if self.merchant_text or self.merchant_words:
            full = [merchant_text(m) for m in rows["MERCHANT"]]
        if self.merchant_text:
            parts.append(self._block(self.mchr, full, self._mchr_names(), rows.index))
        if self.merchant_words:
            parts.append(self._block(self.mword, full, self._mword_names(), rows.index))
        if self.item_text:
            parts.append(self._block(self.ichr, self._items(rows), self._ichr_names(), rows.index))
        out = pd.concat(parts, axis=1)
        out.insert(0, "amount", rows["AMOUNT"].astype(float).to_numpy())
        out.insert(0, "merchant", pd.Categorical(merchant, categories=self.merchants))
        out.insert(0, "mcc", pd.Categorical(mcc, categories=self.mccs))
        return out
