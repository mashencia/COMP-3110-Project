def find_product(catalog, product_id):
    for entry in catalog:
        if entry["id"] == product_id:
            return entry
    return None
