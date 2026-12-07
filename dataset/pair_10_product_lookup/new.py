def find_product(catalog, target_id):
    for product in catalog:
        if product["id"] == target_id:
            return product
    return None
