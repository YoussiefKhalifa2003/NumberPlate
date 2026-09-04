from src.train import train

if __name__ == "__main__":
    report = train()
    overall = report.get("test_2026", {}).get("overall", {})
    print("2026 holdout (unseen year):", overall)
    print("by digits:", report.get("test_2026", {}).get("by_digits", {}))
