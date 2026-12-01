import os

import pandas as pd
import plotly.express as px
import streamlit as st


st.set_page_config(
    page_title="Adidas Sales Dashboard",
    layout="wide",
)

DATA_FILE = "Adidas.csv"
LOGO_FILE = "images.png"
TEMPLATE = "gridon"

st.markdown(
    "<style>div.block-container {padding-top: 1rem;}</style>",
    unsafe_allow_html=True,
)



@st.cache_data
def load_data(path: str) -> pd.DataFrame:
    """Read once, clean once, cache the result (fast reruns on every filter change)."""
    data = pd.read_excel(path)
    data["InvoiceDate"] = pd.to_datetime(data["InvoiceDate"], errors="coerce")
    data = data.dropna(subset=["InvoiceDate"])
    data["Month"] = data["InvoiceDate"].dt.to_period("M").dt.to_timestamp()
    return data


def money(x: float) -> str:
    for div, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(x) >= div:
            return f"${x / div:,.2f}{suffix}"
    return f"${x:,.0f}"


def pct_delta(cur: float, prev: float):
    """% change vs previous period, or None when there is nothing to compare."""
    if not prev:
        return None
    return f"{(cur - prev) / prev * 100:+.1f}%"


def show(fig):
    """One place to render every chart (change width/theme here only)."""
    st.plotly_chart(fig, width="stretch")


def data_expander(frame: pd.DataFrame, label: str, file_name: str):
    """Expandable table + CSV download, replaces the repeated expander/button code."""
    with st.expander(label):
        st.dataframe(frame, width="stretch")
        st.download_button(
            "Get Data",
            data=frame.to_csv(index=False).encode("utf-8"),
            file_name=file_name,
            mime="text/csv",
            key=f"dl_{file_name}",
        )


def summarise(frame: pd.DataFrame, by: str) -> pd.DataFrame:
    """Sales, profit, units, orders and weighted margin grouped by one column."""
    out = frame.groupby(by, as_index=False).agg(
        TotalSales=("TotalSales", "sum"),
        OperatingProfit=("OperatingProfit", "sum"),
        UnitsSold=("UnitsSold", "sum"),
        Orders=("TotalSales", "size"),
    )
    # Weighted margin = total profit / total sales (NOT the mean of row margins)
    out["Margin"] = out["OperatingProfit"] / out["TotalSales"]
    return out



try:
    df = load_data(DATA_FILE)
except FileNotFoundError:
    st.error(f"Could not find '{DATA_FILE}'. Keep it in the same folder as this script.")
    st.stop()


FILTER_KEYS = ["f_dates", "f_region", "f_retailer", "f_product", "f_method"]


def reset_filters():
    for k in FILTER_KEYS:
        st.session_state.pop(k, None)


st.sidebar.header("🔎 Filters")

min_d = df["InvoiceDate"].min().date()
max_d = df["InvoiceDate"].max().date()

date_range = st.sidebar.date_input(
    "Date range",
    value=(min_d, max_d),
    min_value=min_d,
    max_value=max_d,
    key="f_dates",
)
if not isinstance(date_range, (tuple, list)) or len(date_range) != 2:
    st.info("Select both a start and an end date in the sidebar.")
    st.stop()


def multi(label: str, column: str, key: str):
    options = sorted(df[column].dropna().unique())
    return st.sidebar.multiselect(label, options, default=options, key=key)


regions = multi("Region", "Region", "f_region")
retailers = multi("Retailer", "Retailer", "f_retailer")
products = multi("Product", "Product", "f_product")
methods = multi("Sales Method", "SalesMethod", "f_method")

st.sidebar.button("↺ Reset filters", on_click=reset_filters, width="stretch")

# Everything except the date -> reused for the "previous period" comparison
base_mask = (
    df["Region"].isin(regions)
    & df["Retailer"].isin(retailers)
    & df["Product"].isin(products)
    & df["SalesMethod"].isin(methods)
)
start, end = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
in_range = (df["InvoiceDate"] >= start) & (df["InvoiceDate"] < end + pd.Timedelta(days=1))

fdf = df[base_mask & in_range].copy()

# Previous window of equal length, directly before the selected one
span = (end - start) + pd.Timedelta(days=1)
prev_start = start - span
prev_mask = (df["InvoiceDate"] >= prev_start) & (df["InvoiceDate"] < start)
pdf = df[base_mask & prev_mask]

if fdf.empty:
    st.warning("No data matches the current filters. Adjust or reset them in the sidebar.")
    st.stop()

st.sidebar.caption(f"{len(fdf):,} of {len(df):,} transactions selected")


logo_col, title_col, date_col = st.columns([0.15, 0.65, 0.2])

with logo_col:
    if os.path.exists(LOGO_FILE):
        st.image(LOGO_FILE, width=200)

with title_col:
    st.markdown(
        "<h1 style='text-align:center; color:red;'>Adidas Interactive Sales Dashboard</h1>",
        unsafe_allow_html=True,
    )

with date_col:
    # Data's own last date, not today's date
    st.write(f"**Data up to:**  \n{df['InvoiceDate'].max():%d %B %Y}")

sales = fdf["TotalSales"].sum()
profit = fdf["OperatingProfit"].sum()
units = fdf["UnitsSold"].sum()
orders = len(fdf)
margin = profit / sales if sales else 0
aov = sales / orders if orders else 0

p_sales = pdf["TotalSales"].sum()
p_profit = pdf["OperatingProfit"].sum()
p_units = pdf["UnitsSold"].sum()
p_orders = len(pdf)
p_margin = p_profit / p_sales if p_sales else None
p_aov = p_sales / p_orders if p_orders else None

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Total Sales", money(sales), pct_delta(sales, p_sales))
k2.metric("Operating Profit", money(profit), pct_delta(profit, p_profit))
k3.metric(
    "Operating Margin",
    f"{margin * 100:.1f}%",
    None if p_margin is None else f"{(margin - p_margin) * 100:+.1f} pp",
)
k4.metric("Units Sold", f"{units:,.0f}", pct_delta(units, p_units))
k5.metric("Avg Order Value", money(aov), None if p_aov is None else pct_delta(aov, p_aov))
st.caption("Deltas compare against the previous period of equal length (blank if no earlier data).")

st.divider()


retailer_data = summarise(fdf, "Retailer").sort_values("TotalSales", ascending=False)
region_data = summarise(fdf, "Region").sort_values("TotalSales", ascending=False)
product_data = summarise(fdf, "Product").sort_values("TotalSales", ascending=False)
method_data = summarise(fdf, "SalesMethod")
monthly_data = summarise(fdf, "Month").sort_values("Month")
monthly_data["Month_Year"] = monthly_data["Month"].dt.strftime("%b'%y")


tab_over, tab_ret, tab_reg, tab_prof, tab_eda, tab_ins = st.tabs(
    [" Overview", " Retailers & Products", " Regions", " Profitability", " EDA", " Insights"]
)

with tab_over:
    c1, c2 = st.columns([0.6, 0.4])

    with c1:
        fig = px.line(
            monthly_data,
            x="Month",
            y="TotalSales",
            markers=True,
            title="Total Sales Over Time",
            labels={"TotalSales": "Total Sales ($)"},
            template=TEMPLATE,
        )
        fig.update_xaxes(tickformat="%b'%y", dtick="M1", tickangle=-60)
        show(fig)

    with c2:
        palette = px.colors.qualitative.Bold
        color_map = {m: palette[i % len(palette)] for i, m in enumerate(sorted(df["SalesMethod"].unique()))}
        fig = px.pie(
            method_data,
            names="SalesMethod",
            values="TotalSales",
            title="Sales by Sales Method",
            color="SalesMethod",
            color_discrete_map=color_map,
            hole=0.45,
            template=TEMPLATE,
        )
        fig.update_traces(
            textinfo="percent+label",
            textfont_color="white",
            marker_line_color="black",
            marker_line_width=1,
        )
        show(fig)

    # Explains the sales jump a recruiter will ask about
    fig = px.bar(
        monthly_data,
        x="Month",
        y="Orders",
        title="Transactions per Month (data volume check)",
        template=TEMPLATE,
    )
    fig.update_xaxes(tickformat="%b'%y", dtick="M1", tickangle=-60)
    show(fig)
    st.caption(
        "If sales jump in a month where transaction count also jumps, the cause is "
        "more recorded transactions, not necessarily better performance."
    )

    data_expander(
        monthly_data.drop(columns=["Month"]).round(4), "Monthly Sales table", "monthly_sales.csv"
    )

with tab_ret:
    c1, c2 = st.columns(2)

    with c1:
        fig = px.bar(
            retailer_data,
            x="Retailer",
            y="TotalSales",
            title="Sales by Retailer",
            labels={"TotalSales": "Total Sales ($)"},
            template=TEMPLATE,
        )
        show(fig)

    with c2:
        fig = px.bar(
            product_data,
            x="Product",
            y="TotalSales",
            title="Sales by Product",
            labels={"TotalSales": "Total Sales ($)"},
            template=TEMPLATE,
        )
        show(fig)

    c3, c4 = st.columns(2)

    with c3:
        fig = px.bar(
            product_data.sort_values("UnitsSold", ascending=False),
            x="Product",
            y="UnitsSold",
            title="Units Sold by Product",
            template=TEMPLATE,
        )
        show(fig)

    with c4:
        pivot = fdf.pivot_table(
            index="Retailer", columns="Product", values="TotalSales", aggfunc="sum", fill_value=0
        )
        fig = px.imshow(
            (pivot / 1e6).round(1),
            text_auto=True,
            aspect="auto",
            color_continuous_scale="Blues",
            title="Sales ($M): Retailer x Product",
            template=TEMPLATE,
        )
        show(fig)

    data_expander(retailer_data.round(4), "Retailer-wise Sales table", "retailer_sales.csv")
    data_expander(product_data.round(4), "Product-wise Sales table", "product_sales.csv")


with tab_reg:
    c1, c2 = st.columns(2)

    with c1:
        fig = px.bar(
            region_data,
            x="Region",
            y="TotalSales",
            title="Total Sales by Region",
            labels={"TotalSales": "Total Sales ($)"},
            template=TEMPLATE,
        )
        show(fig)

    with c2:
        reg_ret = fdf.groupby(["Region", "Retailer"], as_index=False)["TotalSales"].sum()
        fig = px.bar(
            reg_ret,
            x="Region",
            y="TotalSales",
            color="Retailer",
            title="Region Sales split by Retailer",
            labels={"TotalSales": "Total Sales ($)"},
            template=TEMPLATE,
        )
        show(fig)

    reg_month = fdf.groupby(["Month", "Region"], as_index=False)["TotalSales"].sum()
    fig = px.line(
        reg_month,
        x="Month",
        y="TotalSales",
        color="Region",
        title="Regional Sales Trend",
        labels={"TotalSales": "Total Sales ($)"},
        template=TEMPLATE,
    )
    fig.update_xaxes(tickformat="%b'%y", dtick="M1", tickangle=-60)
    show(fig)

    data_expander(region_data.round(4), "Region-wise Sales table", "region_sales.csv")

with tab_prof:
    c1, c2 = st.columns(2)

    with c1:
        d = retailer_data.sort_values("Margin", ascending=False)
        fig = px.bar(
            d,
            x="Retailer",
            y="Margin",
            title="Operating Margin by Retailer",
            template=TEMPLATE,
        )
        fig.update_yaxes(tickformat=".0%")
        show(fig)

    with c2:
        d = product_data.sort_values("Margin", ascending=False)
        fig = px.bar(
            d,
            x="Product",
            y="Margin",
            title="Operating Margin by Product",
            template=TEMPLATE,
        )
        fig.update_yaxes(tickformat=".0%")
        show(fig)

    fig = px.scatter(
        retailer_data,
        x="TotalSales",
        y="Margin",
        size="UnitsSold",
        color="Retailer",
        title="Who sells a lot but earns poorly? (bubble size = units sold)",
        labels={"TotalSales": "Total Sales ($)"},
        template=TEMPLATE,
        size_max=50,
    )
    fig.update_yaxes(tickformat=".0%")
    show(fig)

    pivot_m = fdf.groupby(["Retailer", "Product"]).apply(
        lambda g: g["OperatingProfit"].sum() / g["TotalSales"].sum() if g["TotalSales"].sum() else 0,
        include_groups=False,
    ).unstack()
    fig = px.imshow(
        (pivot_m * 100).round(1),
        text_auto=True,
        aspect="auto",
        color_continuous_scale="RdYlGn",
        title="Operating Margin (%): Retailer x Product",
        template=TEMPLATE,
    )
    show(fig)

    data_expander(retailer_data.round(4), "Profitability table (by retailer)", "retailer_profit.csv")

with tab_eda:
    c1, c2 = st.columns(2)

    with c1:
        fig = px.box(
            fdf,
            x="Retailer",
            y="TotalSales",
            title="Sales Distribution by Retailer",
            points="outliers",
            template=TEMPLATE,
        )
        show(fig)

    with c2:
        sample = fdf.sample(min(len(fdf), 4000), random_state=42)  # keeps the chart fast
        fig = px.scatter(
            sample,
            x="UnitsSold",
            y="TotalSales",
            color="Product",
            opacity=0.6,
            title="Units Sold vs Total Sales",
            hover_data=["Retailer", "Region"],
            template=TEMPLATE,
        )
        show(fig)

    c3, c4 = st.columns(2)

    with c3:
        fig = px.histogram(
            fdf,
            x="TotalSales",
            nbins=40,
            log_y=True,
            title="Distribution of Total Sales (log count)",
            template=TEMPLATE,
        )
        show(fig)

    with c4:
        fig = px.histogram(
            fdf,
            x="OperatingMargin",
            nbins=30,
            title="Operating Margin Distribution",
            template=TEMPLATE,
        )
        show(fig)

    # Correlation: numeric columns only, IDs removed, rounded for readability
    num_cols = [c for c in fdf.select_dtypes(include="number").columns if not c.lower().endswith("id")]
    corr = fdf[num_cols].corr().round(2)
    fig = px.imshow(
        corr,
        text_auto=True,
        aspect="auto",
        zmin=-1,
        zmax=1,
        color_continuous_scale="RdBu_r",
        title="Correlation Between Numerical Variables",
        template=TEMPLATE,
    )
    show(fig)

with tab_ins:
    st.subheader("Auto-generated insights for the current filters")

    top_ret = retailer_data.iloc[0]
    top_reg = region_data.iloc[0]
    top_prod = product_data.iloc[0]
    best_margin_prod = product_data.sort_values("Margin", ascending=False).iloc[0]
    worst_margin_ret = retailer_data.sort_values("Margin").iloc[0]
    best_margin_ret = retailer_data.sort_values("Margin", ascending=False).iloc[0]
    best_month = monthly_data.sort_values("TotalSales", ascending=False).iloc[0]
    online_row = method_data[method_data["SalesMethod"].str.lower() == "online"]

    st.markdown(f"- **Top retailer:** {top_ret['Retailer']} with {money(top_ret['TotalSales'])} "
                f"({top_ret['TotalSales'] / sales:.1%} of sales).")
    st.markdown(f"- **Top region:** {top_reg['Region']} with {money(top_reg['TotalSales'])} "
                f"({top_reg['TotalSales'] / sales:.1%} of sales).")
    st.markdown(f"- **Top product by sales:** {top_prod['Product']} ({money(top_prod['TotalSales'])}).")
    st.markdown(f"- **Most profitable product (margin):** {best_margin_prod['Product']} "
                f"at {best_margin_prod['Margin']:.1%}.")
    st.markdown(f"- **Highest-margin retailer:** {best_margin_ret['Retailer']} ({best_margin_ret['Margin']:.1%}); "
                f"**lowest:** {worst_margin_ret['Retailer']} ({worst_margin_ret['Margin']:.1%}).")
    st.markdown(f"- **Best month:** {best_month['Month']:%B %Y} with {money(best_month['TotalSales'])}.")
    if not online_row.empty:
        st.markdown(f"- **Online share of sales:** {online_row.iloc[0]['TotalSales'] / sales:.1%}.")

    st.info(
        "Next upgrade: send these KPIs to the Claude API for written recommendations, "
        "and add a sales forecast."
    )

st.divider()
