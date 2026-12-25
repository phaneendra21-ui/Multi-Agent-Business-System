"""Choose a directional demo profile using the declared industry first."""

def demo_sector(business:dict) -> str:
    terms={
        "packaging":("packaging","compost","molded fiber","molded-fiber"),
        "education":("education","tutor","learning","school"),
        "food":("grocery","grocer","produce","food retail"),
    }
    for field in ("industry","idea","name"):
        text=str(business.get(field) or "").lower()
        for sector,words in terms.items():
            if any(word in text for word in words): return sector
    return "general"
