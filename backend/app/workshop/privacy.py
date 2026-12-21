"""Minimise free text before model calls and before returning dialogue memory."""
import re
import unicodedata

# Drop the whole identifying clause, including compound names and particles.
IDENTITY = re.compile(
    r"\b(?:jeg hedder|mit navn er|jeg er(?!\s+(?:interesseret|på|i|ude|ved|ikke)\b)|jeg heter|navnet mitt er|jag heter|mitt namn är|"
    r"my name is|my name['’]s|(?:i am|i['’]m)(?!\s+(?:looking|interested|trying|having|here|not|wondering|calling|in)\b)|this is|call me|"
    r"ich hei(?:ße|sse)|mein name ist|ich bin|je m['’]appelle|mon nom est|je suis|"
    r"me llamo|mi nombre es|soy|mi chiamo|meu nome é|ik heet|mijn naam is|"
    r"nazywam się|mam na imię|benim adım|adım|меня зовут|اسمي|"
    r"(?:navn|name|nom|nombre|naam)\s*:)(?=\s|:|(?<=:))[:\s]*"
    r"(?=\w)[^,;!?\n]*?(?=[,;!?\n]|(?<!\b\w)[.]\s|$|\s+(?:and|og|und|et|y)\s+(?:i|jeg|ich|je|quiero)\b)",
    re.I,
)
CONTACT = re.compile(r"(?:https?://|www\.)\S+|\S*[@\d]\S*|\b[A-Za-z_-]{24,}\b", re.I)


def scrub(text):
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    text = re.sub(r"[^\S\n]+", " ", text)
    text = IDENTITY.sub("", text)
    return " ".join(CONTACT.sub("", text).split()).strip(" ,;.")
