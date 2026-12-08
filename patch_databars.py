#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""patch_databars.py — fix data bar LENGTH destroyed by openpyxl round-trips.

openpyxl re-serializes every <dataBar> rule as
    <cfvo type="min" val="0"/> and <cfvo type="max" val="0"/>
so the bar scale becomes 0..max instead of min..max:
negative values fall OUTSIDE the scale and bar lengths no longer match the
numbers. Excel's original rules were <cfvo type="min"/> / <cfvo type="max"/>
(auto scale).

This patch ONLY restores the auto scale (plus Excel-default bar extents
0..100 instead of openpyxl's 10..90). Colors are NOT touched — negative red /
positive green rendering is left exactly as the current pipeline produces.

Usage:
  python patch_databars.py path/to/workbook.xlsx
"""
import sys, re, zipfile, shutil
from pathlib import Path


def patch_sheet(xml: str) -> str:
    xml = re.sub(r'<cfvo type="min" val="0"\s*/?>', "<cfvo type=\"min\" />", xml)
    xml = re.sub(r'<cfvo type="max" val="0"\s*/?>', "<cfvo type=\"max\" />", xml)
    xml = xml.replace('minLength="10"', 'minLength="0"')
    xml = xml.replace('maxLength="90"', 'maxLength="100"')
    return xml


def patch_file(path: str) -> int:
    src = Path(path)
    dst = Path(str(src) + ".patched.tmp")
    total = 0
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if re.match(r"xl/worksheets/sheet\d+\.xml$", item.filename):
                before = data.decode("utf-8")
                data = patch_sheet(before).encode("utf-8")
                total += before.count('<cfvo type="min" val="0"')
            zout.writestr(item, data)
    shutil.move(str(dst), str(src))
    return total


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python patch_databars.py <workbook.xlsx>")
    print("patched sheets:", patch_file(sys.argv[1]))
