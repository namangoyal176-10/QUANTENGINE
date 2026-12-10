"""Short lessons with scored comprehension checks."""

LESSONS = [
    (
        "markets",
        "Market foundations",
        (
            "A share represents a fractional ownership interest. NSE and BSE are "
            "exchanges where buyers and sellers submit orders. An index follows a basket. A market order prioritizes "
            "execution, while a limit order sets a price bound."
        ),
        "Which order constrains the price you may pay?",
        ["Market order", "Buy limit order", "Both"],
        1,
        "Compare a buy limit at ₹500 with a market order when the ask is ₹505.",
    ),
    (
        "charts",
        "Reading price action",
        (
            "A candle describes open, high, low and close. The wick shows intraperiod "
            "extremes. Volume counts units traded. A daily candle cannot tell you which intraday extreme came first."
        ),
        "A stop and target appear inside one daily candle. Which filled first?",
        ["The target", "The stop", "The candle alone cannot tell you"],
        2,
        "Inspect the open, close and wicks on the market chart.",
    ),
    (
        "indicators",
        "Technical indicators",
        (
            "SMA assigns equal weight to observations, while EMA emphasizes recent "
            "prices. RSI summarizes up and down magnitude. ATR summarizes range including gaps. MACD compares moving averages. "
            "ADX measures trend strength. Bollinger Bands express dispersion around an average; VWAP weights prices by volume."
        ),
        "Which indicator directly incorporates price gaps into its range calculation?",
        ["ATR", "SMA", "RSI"],
        0,
        "Compare ATR and RSI on two different symbols in the terminal.",
    ),
    (
        "fundamentals",
        "Reading company accounts",
        (
            "An income statement tracks revenue and expenses. The balance sheet "
            "lists assets, liabilities and equity at a point in time. Cash flow tracks cash movement. Valuation compares "
            "price to a financial measure and requires context about growth, debt and cyclicality."
        ),
        "Which statement shows cash received and spent over a period?",
        ["Balance sheet", "Cash flow statement", "Price chart"],
        1,
        "Pick a permitted company report and compare earnings with operating cash flow.",
    ),
    (
        "strategies",
        "Building a strategy",
        (
            "Momentum and trend strategies look for continuation. Mean reversion looks "
            "for normalization. Write entry and exit rules before evaluating results and test with identical execution assumptions."
        ),
        "When can a strategy using the final close first act on that signal?",
        ["Before the same open", "At the next available execution opportunity", "Before today’s close"],
        1,
        "Compare a breakout and mean-reversion rule in Strategy Lab.",
    ),
    (
        "risk",
        "Position sizing and risk",
        (
            "Size depends on budget, exposure, planned loss per share and execution costs. "
            "If the stop gaps, loss can exceed the planned amount. Correlated assets can magnify portfolio losses."
        ),
        "A ₹1,000 budget and ₹17 planned loss per share permit at most how many whole shares?",
        ["59", "58", "60"],
        1,
        "Enter the ₹500/₹530/₹485 fixture in Trade Planner and audit the result.",
    ),
    (
        "quant",
        "Probability and backtesting",
        (
            "Expected value weights each possible net outcome by probability. "
            "Use chronological evaluation and purge overlapping labels. Repeatedly changing settings after holdout review "
            "weakens the independence of the holdout."
        ),
        "What makes a final holdout independent?",
        [
            "It is revisited while tuning",
            "It includes future features",
            "It stays untouched during model selection",
        ],
        2,
        "Add a nonzero expiry outcome in the trade planner and compare expectancy.",
    ),
    (
        "practice",
        "Simulated trade review",
        (
            "Record the planned entry, stop, target, position size and rationale. "
            "After closing, reconcile the cash ledger and compare the actual exit with the plan. One outcome is weak evidence."
        ),
        "Which helps you evaluate whether you followed a trading rule?",
        ["A recorded plan and execution history", "Price direction alone", "A single winning trade"],
        0,
        "Complete a replay and round-trip paper order, then reconcile the ledger.",
    ),
]


def catalog():
    return [
        {"id": key, "title": title, "body": body, "question": question, "choices": choices, "exercise": exercise}
        for key, title, body, question, choices, _, exercise in LESSONS
    ]


def grade(lesson_id, answer):
    return next((answer == correct for key, _, _, _, _, correct, _ in LESSONS if key == lesson_id), None)
