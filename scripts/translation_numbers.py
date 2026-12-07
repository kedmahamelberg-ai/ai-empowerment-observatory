"""Exact number notation checks for headline translation, without model calls.

This compares whole quantities, never substrings. It is not a semantic review
of a number's subject, denominator, qualifier, or a translated model identity.
"""
from decimal import Decimal
import re

MAGNITUDES = {'thousand': 1000, 'million': 1000000, 'milliard': 1000000000,
              'billion': 1000000000, 'trillion': 1000000000000}
CHINESE_MAGNITUDES = {'百': 100, '千': 1000, '万': 10000, '十万': 100000,
                      '百万': 1000000, '千万': 10000000, '亿': 100000000,
                      '万亿': 1000000000000}


def decimal_spelling(token):
    # A one/two-place comma fraction is a decimal; grouped thousands are not.
    if token.endswith('%'):
        return decimal_spelling(token[:-1]) + '%'
    if re.fullmatch(r'\d+,\d{1,2}', token):
        return token.replace(',', '.')
    return token.replace(',', '')


def scaled(token, magnitude):
    value = Decimal(decimal_spelling(token)) * magnitude
    result = format(value, 'f')
    return result.rstrip('0').rstrip('.') if '.' in result else result


def quantities(text):
    text = text.replace('％', '%')
    text = re.sub(r'(?<![\d.,])(\d{1,3}(?:[ \u00a0\u202f]\d{3})+)(?!\d)',
                  lambda m: re.sub(r'[ \u00a0\u202f]', '', m[1]), text)
    text = re.sub(r'(?<![\d.,])(\d+(?:[.,]\d+)*)(?:\s+|-)(thousand|million|milliard|billion|trillion)s?\b',
                  lambda m: scaled(m[1], MAGNITUDES[m[2].lower()]), text, flags=re.I)
    text = re.sub(r'(?<![\d.,])([0-9]+(?:\.[0-9]+)?)(万亿|亿|万|千)(?!分)',
                  lambda m: scaled(m[1], CHINESE_MAGNITUDES[m[2]]), text)
    # Require a classifier and a bounded numeral, never interpret idioms such
    # as 千万不能 or turn 三千余人 into one thousand people.
    text = re.sub(r'(?<![\d零〇一二两三四五六七八九十百千万亿数几壹贰叁肆伍陆柒捌玖拾佰仟萬億])(?:超|逾|近|约)(千万|百万|十万|百|千|万|亿)(?=[个名人项家元])',
                  lambda m: str(CHINESE_MAGNITUDES[m[1]]), text)
    text = re.sub(r'(?<![\d零〇一二两三四五六七八九十百千万亿数几壹贰叁肆伍陆柒捌玖拾佰仟萬億])(千万|百万|十万|百|千|万|亿)余(?=[个名人项家元])',
                  lambda m: str(CHINESE_MAGNITUDES[m[1]]), text)
    text = re.sub(r'(?<![\d.,])(\d+(?:[.,]\d+)?)\s+(?:per\s+cent|percent|pour\s+cent)\b',
                  lambda m: m[1]+'%', text, flags=re.I)
    return {decimal_spelling(re.sub(r'\s+', '', token))
            for token in re.findall(r'\d+(?:[.,]\d+)*(?:\s*%)?', text)}


def missing_quantities(original, english):
    """Return source quantities a translation lost or changed, sorted for QC."""
    return sorted(quantities(original) - quantities(english))
