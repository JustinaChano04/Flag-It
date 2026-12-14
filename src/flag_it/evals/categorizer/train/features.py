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
- `merchant_profile`: what the merchant's unlabeled history says about it: how many charges, how
  varied their item text is (entropy of the first item word, share of distinct texts, share left
  blank) and how varied their amounts are. A merchant whose item text varies is usually one whose
  categories vary (AMAZON), so the model learns when to trust the item text over the merchant. It
  reads every prepared row, labeled or not, dated on or before the last training row; a merchant
  with no such rows gets missing values.
- `item_embed`: what a pretrained sentence model (`train.embed_model`) makes of the item text,
  turned into one probability per category by a logistic regression on its vector, so "toner" and
  "ink cartridge" land together without either word being in the vocabulary. The logistic
  regression learns from the labels, so a training row's probabilities come from a copy fit on the
  other inner folds (out-of-fold); other rows get the copy fit on every training row. Blank or
  generic item text gets missing values. Vectors are computed once, before training
  (`embed_texts`), since they read only the row's own text.
- `cardholder_mcc`: what the cardholder usually buys: the share of their last `history_size`
  charges (strictly earlier dates, labeled or not) in each MCC lookup category, and how many there
  were. The LLM labeler saw the same 10 charges, so the labels partly rest on them. A cardholder
  with no earlier charge gets missing shares. Each row's values depend only on charges before it,
  never on labels, so they are computed once for every row (`cardholder_history`).

Everything learned (merchant buckets, MCC levels, the TF-IDF vocabularies) is fit on training rows
only. These features use only the row itself; features that read history must use earlier rows only.
"""

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import KFold

from flag_it.intake.normalize import split_processor

RARE = "__rare__"
BLOCKS = (
    "merchant_text",
    "merchant_words",
    "item_text",
    "merchant_profile",
    "item_embed",
    "cardholder_mcc",
)
PROFILE = ("prof_rows", "prof_word_entropy", "prof_distinct", "prof_blank", "prof_amount_sd")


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


def merchant_history(rows: pd.DataFrame, stop: tuple[str, ...] = ()) -> pd.DataFrame:
    """Prepared rows, labeled or not, cut to what `merchant_profile` reads."""
    text = [item_text(i, stop) for i in rows["ITEM_DESCR"].fillna("")]
    return pd.DataFrame(
        {
            "merchant_norm": rows["merchant_norm"].to_numpy(),
            "transaction_date": pd.to_datetime(rows["transaction_date"]).to_numpy(),
            "text": text,
            "first_word": [t.split()[0] if t else "" for t in text],
            "log_amount": np.log1p(rows["AMOUNT"].astype(float).clip(lower=0)).to_numpy(),
        }
    )


def profile_of(history: pd.DataFrame) -> pd.DataFrame:
    """One row per merchant: the `PROFILE` columns. Blank item text counts as one first word."""
    by = history.groupby("merchant_norm")
    n = by.size()
    words = history.groupby(["merchant_norm", "first_word"]).size()
    p = words / words.groupby(level=0).transform("sum")
    out = pd.DataFrame(
        {
            "prof_rows": np.log1p(n),
            "prof_word_entropy": (-(p * np.log2(p))).groupby(level=0).sum(),
            "prof_distinct": by["text"].nunique() / n,
            "prof_blank": (history["first_word"] == "").groupby(history["merchant_norm"]).mean(),
            "prof_amount_sd": by["log_amount"].std(ddof=0),
        }
    )
    return out[list(PROFILE)].astype(np.float32)


def embed_texts(texts, model_name: str) -> pd.DataFrame:
    """One row per distinct non-empty text: its normalized sentence vector, indexed by the text.
    Needs the `embed` extra; uses the local copy of the model when there is one."""
    import torch
    from sentence_transformers import SentenceTransformer

    # lightgbm and torch each load their own OpenMP on macOS; with lightgbm imported first,
    # multithreaded torch segfaults (2026-12-11). One thread embeds the ~10k texts in seconds.
    torch.set_num_threads(1)
    unique = sorted({t for t in texts if t})
    try:
        model = SentenceTransformer(model_name, device="cpu", local_files_only=True)
    except OSError:
        model = SentenceTransformer(model_name, device="cpu")
    vectors = model.encode(unique, batch_size=128, normalize_embeddings=True)
    return pd.DataFrame(vectors, index=pd.Index(unique, name="text"), dtype=np.float32)


def cardholder_history(rows: pd.DataFrame, n: int) -> pd.DataFrame:
    """For every keyed row: `chist_n`, how many of the cardholder's charges fall on earlier dates
    (at most `n`), and `chist_<category>`, the share of the last `n` of them in each MCC lookup
    category. Indexed by `row_key`."""
    cats = sorted(rows["lookup_category"].astype(str).unique())
    r = rows.sort_values(["cardholder", "transaction_date"], kind="stable")
    date = pd.to_datetime(r["transaction_date"]).to_numpy()
    onehot = (r["lookup_category"].astype(str).to_numpy()[:, None] == np.array(cats)).astype(
        np.int32
    )
    holder = r["cardholder"].to_numpy()
    starts = np.flatnonzero(np.r_[True, holder[1:] != holder[:-1]])
    counts = np.zeros((len(r), len(cats)), dtype=np.float32)
    used = np.zeros(len(r), dtype=np.float32)
    for start, end in zip(starts, np.r_[starts[1:], len(r)]):
        running = np.vstack([np.zeros(len(cats), np.int32), onehot[start:end].cumsum(axis=0)])
        d = date[start:end]
        before = np.searchsorted(d, d, side="left")  # charges on earlier dates only
        first = np.maximum(before - n, 0)
        counts[start:end] = running[before] - running[first]
        used[start:end] = before - first
    with np.errstate(invalid="ignore", divide="ignore"):
        shares = counts / used[:, None]  # no earlier charge: 0/0, missing
    out = pd.DataFrame(shares, columns=[f"chist_{c}" for c in cats], index=r["row_key"].to_numpy())
    out.insert(0, "chist_n", used)
    return out[r["row_key"].notna().to_numpy()]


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
    merchant_profile: bool = False
    history: pd.DataFrame | None = field(default=None, repr=False)  # from merchant_history
    item_embed: bool = False
    embeddings: pd.DataFrame | None = field(default=None, repr=False)  # from embed_texts
    embed_folds: int = 5
    embed_c: float = 1.0
    seed: int = 0
    cardholder_mcc: bool = False
    cardholder: pd.DataFrame | None = field(default=None, repr=False)  # from cardholder_history
    merchants: list[str] = field(default_factory=list)
    mccs: list[str] = field(default_factory=list)
    tfidf: TfidfVectorizer | None = None
    mchr: TfidfVectorizer | None = None
    mword: TfidfVectorizer | None = None
    ichr: TfidfVectorizer | None = None
    profile: pd.DataFrame | None = field(default=None, repr=False)
    embed_classes: list[str] = field(default_factory=list)
    embed_model: LogisticRegression | None = field(default=None, repr=False)
    embed_oof: pd.DataFrame | None = field(default=None, repr=False)

    def __getstate__(self) -> dict:
        # the history is only read by fit; a saved model keeps the profile it built
        return {**self.__dict__, "history": None}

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
        if self.merchant_profile:
            if self.history is None:
                raise ValueError("the merchant_profile block needs history (merchant_history)")
            last = pd.to_datetime(train["transaction_date"]).max()
            self.profile = profile_of(self.history[self.history["transaction_date"] <= last])
        if self.item_embed:
            self._fit_embed(train)
        if self.cardholder_mcc and self.cardholder is None:
            raise ValueError("the cardholder_mcc block needs cardholder (cardholder_history)")
        return self

    def _vectors(self, texts: list[str]) -> np.ndarray:
        if self.embeddings is None:
            raise ValueError("the item_embed block needs embeddings (embed_texts)")
        missing = set(texts) - set(self.embeddings.index)
        if missing:
            raise ValueError(f"{len(missing)} item texts have no embedding, e.g. {min(missing)!r}")
        return self.embeddings.loc[texts].to_numpy()

    def _logit(self) -> LogisticRegression:
        return LogisticRegression(C=self.embed_c, max_iter=2000)

    def _proba(self, model: LogisticRegression, x: np.ndarray) -> np.ndarray:
        """Probabilities in `embed_classes` order; a class the model never saw gets 0."""
        out = np.zeros((len(x), len(self.embed_classes)), dtype=np.float32)
        cols = [self.embed_classes.index(c) for c in model.classes_]
        out[:, cols] = model.predict_proba(x)
        return out

    def _fit_embed(self, train: pd.DataFrame) -> None:
        texts = np.array(self._items(train), dtype=object)
        has = np.flatnonzero(texts != "")
        x = self._vectors(list(texts[has]))
        y = train["category"].to_numpy()[has]
        w = train["weight"].to_numpy()[has]
        self.embed_classes = sorted(set(y))
        # each training row's probabilities come from a copy that never saw the row
        oof = np.full((len(train), len(self.embed_classes)), np.nan, dtype=np.float32)
        folds = KFold(self.embed_folds, shuffle=True, random_state=self.seed)
        for fit_i, held_i in folds.split(x):
            model = self._logit().fit(x[fit_i], y[fit_i], sample_weight=w[fit_i])
            oof[has[held_i]] = self._proba(model, x[held_i])
        self.embed_model = self._logit().fit(x, y, sample_weight=w)
        self.embed_oof = pd.DataFrame(
            oof, index=train["row_key"].to_numpy(), columns=self._iemb_names()
        )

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

    def _iemb_names(self) -> list[str]:
        return [f"iemb_{c}" for c in self.embed_classes] if self.item_embed else []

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
            + (list(PROFILE) if self.merchant_profile else [])
            + self._iemb_names()
            + (list(self.cardholder.columns) if self.cardholder_mcc else [])
        )

    @staticmethod
    def _block(
        vectorizer: TfidfVectorizer, texts: list[str], names: list[str], index
    ) -> pd.DataFrame:
        matrix = vectorizer.transform(texts).toarray()
        return pd.DataFrame(matrix, columns=names, index=index, dtype=np.float32)

    def _embed_block(self, rows: pd.DataFrame) -> pd.DataFrame:
        """Out-of-fold probabilities for the rows the block was fit on, the full model's for the
        rest, missing for blank or generic item text."""
        texts = np.array(self._items(rows), dtype=object)
        out = np.full((len(rows), len(self.embed_classes)), np.nan, dtype=np.float32)
        has = np.flatnonzero(texts != "")
        if len(has):
            out[has] = self._proba(self.embed_model, self._vectors(list(texts[has])))
        keys = rows["row_key"].to_numpy()
        fitted = np.flatnonzero(pd.Index(keys).isin(self.embed_oof.index))
        out[fitted] = self.embed_oof.loc[keys[fitted]].to_numpy()
        return pd.DataFrame(out, columns=self._iemb_names(), index=rows.index)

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
        if self.merchant_profile:
            known = self.profile.reindex(rows["merchant_norm"].to_numpy())
            parts.append(known.set_axis(rows.index))
        if self.item_embed:
            parts.append(self._embed_block(rows))
        if self.cardholder_mcc:
            keys = rows["row_key"].to_numpy()
            missing = set(keys) - set(self.cardholder.index)
            if missing:
                raise ValueError(
                    f"{len(missing)} rows have no cardholder history, e.g. {min(missing)}"
                )
            parts.append(self.cardholder.loc[keys].set_axis(rows.index))
        out = pd.concat(parts, axis=1)
        out.insert(0, "amount", rows["AMOUNT"].astype(float).to_numpy())
        out.insert(0, "merchant", pd.Categorical(merchant, categories=self.merchants))
        out.insert(0, "mcc", pd.Categorical(mcc, categories=self.mccs))
        return out
