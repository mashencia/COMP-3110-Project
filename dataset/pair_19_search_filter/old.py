def filter_records(records):
    enabled = [r for r in records if r["enabled"]]
    recent = [r for r in enabled if r["year"] >= 2020]
    result = sorted(recent, key=lambda r: r["name"])
    return result
