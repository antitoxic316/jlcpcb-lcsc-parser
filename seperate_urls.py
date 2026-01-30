import pandas as pd


csv = pd.read_csv("o.csv")

csv2 = pd.DataFrame(csv, columns=["Comment", "Designator", "Footprint", "LCSC"])

csv2.to_csv("o2.csv", index=False)