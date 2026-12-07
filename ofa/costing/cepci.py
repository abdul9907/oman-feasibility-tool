"""Chemical Engineering Plant Cost Index (CEPCI, 1957-59 = 100), annual averages.

Source: Chemical Engineering magazine, Economic Indicators page, September 2024 issue
(https://www.chemengonline.com/wp-content/uploads/2024/08/19_CHE_0924_EconInd_p45.pdf), retrieved 7 Dec 2026;
2023 value confirmed by https://chemengonline.com/2023-cepci-annual-average-value-decreases-from-previous-year.
The 2024 and 2025 annual values are behind the magazine's paywall: CE reports only that 2025 was 1.6 % above
2024. 2023 is therefore the latest verified annual value and the default; enter a newer value if you have it.
"""
CEPCI = {2016: 541.7, 2017: 567.5, 2018: 603.1, 2019: 607.5, 2020: 596.2, 2021: 708.8, 2022: 816.0,
         2023: 797.9}
LATEST_YEAR = 2023
DEFAULT_TARGET = CEPCI[LATEST_YEAR]
SOURCE = "Chemical Engineering, Economic Indicators, Sept 2024 (annual CEPCI 2016-2023)"
