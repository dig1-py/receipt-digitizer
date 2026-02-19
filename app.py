import streamlit as st
import pandas as pd
from datetime import datetime
import json
import uuid
import plotly.express as px
import plotly.graph_objects as go
import cv2
import easyocr
import re
import os

# PAGE CONFIG
st.set_page_config(
    page_title="Receipt Digitizer",
    page_icon="💼",
    layout="wide"
)

# CLEAN MINIMAL STYLING
st.markdown("""
<style>

@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

/* Header */
h1 {
    font-weight: 700;
    font-size: 2.6rem;
    text-align: center;
    margin-bottom: 0.3rem;
}

.subtitle {
    text-align: center;
    color: #6b7280;
    font-size: 1.05rem;
    margin-bottom: 2rem;
}

/* File uploader */
[data-testid="stFileUploader"] {
    border: 2px dashed #4f46e5;
    border-radius: 12px;
    padding: 2rem;
    background-color: #f8f9ff;
}

/* Buttons */
.stButton>button {
    border-radius: 8px;
    font-weight: 600;
    padding: 0.6rem 1.2rem;
}

.stButton>button[kind="primary"] {
    background-color: #4f46e5;
    color: white;
}

/* Success message */
.stSuccess {
    background-color: #e6f9f0;
    border-left: 6px solid #16a34a;
    color: #065f46;
}

/* Cards */
[data-testid="stMetric"] {
    background-color: #f9fafb;
    padding: 1rem;
    border-radius: 10px;
    border: 1px solid #e5e7eb;
}

</style>
""", unsafe_allow_html=True)

# OCR CLASS
class ReceiptScanner:
    def __init__(self):
        self.reader = easyocr.Reader(['en'], gpu=False)

    def preprocess_image(self, image_path):
        img = cv2.imread(image_path)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(2.0, (8, 8))
        enhanced = clahe.apply(gray)
        enhanced = cv2.GaussianBlur(enhanced, (3, 3), 0)
        return enhanced

    def extract_text(self, image_path):
        enhanced = self.preprocess_image(image_path)
        results = self.reader.readtext(enhanced)
        return [r[1] for r in results]

    def parse_receipt(self, text_lines):
        data = {
            'merchant': '',
            'date': '',
            'total': 0.0,
            'raw_text': '\n'.join(text_lines)
        }

        if text_lines:
            data['merchant'] = max(text_lines[:3], key=len)

        data['total'] = self.find_total(text_lines)
        data['date'] = self.find_date(text_lines)
        return data

    def find_total(self, text_lines):
        amounts = []
        for line in text_lines:
            found = re.findall(r'\$?\s*\d+[.,]\d{2}', line)
            for amt in found:
                try:
                    amounts.append(float(amt.replace('$','').replace(',','.')))
                except:
                    pass
        return max(amounts) if amounts else 0.0

    def find_date(self, text_lines):
        patterns = [
            r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}',
            r'\d{4}[/-]\d{1,2}[/-]\d{1,2}'
        ]
        for line in text_lines:
            for p in patterns:
                m = re.search(p, line)
                if m:
                    return m.group()
        return datetime.now().strftime("%Y-%m-%d")


@st.cache_resource
def get_scanner():
    return ReceiptScanner()


# SESSION STATE
if "expenses" not in st.session_state:
    st.session_state.expenses = []


# HEADER
st.markdown("# Receipt Digitizer")
st.markdown('<p class="subtitle">AI-powered receipt processing and expense tracking</p>', unsafe_allow_html=True)

# TABS
tab1, tab2, tab3 = st.tabs(["Upload Receipt", "View Expenses", "Analytics"])

# TAB 1 — UPLOAD
with tab1:
    col1, col2 = st.columns(2)

    with col1:
        uploaded_file = st.file_uploader("Upload Receipt Image", type=["jpg","jpeg","png"])
        if uploaded_file:
            st.image(uploaded_file, use_column_width=True)

    with col2:
        if uploaded_file:
            temp_path = f"temp_{uuid.uuid4().hex}.jpg"
            with open(temp_path, "wb") as f:
                f.write(uploaded_file.getbuffer())

            with st.spinner("Processing receipt..."):
                scanner = get_scanner()
                text_lines = scanner.extract_text(temp_path)
                receipt_data = scanner.parse_receipt(text_lines)

            st.success("Extraction complete")

            with st.form("form"):
                merchant = st.text_input("Merchant", receipt_data["merchant"])
                date = st.text_input("Date", receipt_data["date"])
                total = st.number_input("Amount", value=float(receipt_data["total"]), step=0.01)

                category = st.selectbox("Category", [
                    "Food & Dining","Groceries","Transportation","Shopping",
                    "Entertainment","Utilities","Healthcare","Travel","Other"
                ])

                submitted = st.form_submit_button("Save Expense")

                if submitted:
                    st.session_state.expenses.append({
                        "Date": date,
                        "Merchant": merchant,
                        "Category": category,
                        "Amount": float(total)
                    })
                    st.success("Saved successfully")

            if os.path.exists(temp_path):
                os.remove(temp_path)
        else:
            st.info("Upload a receipt to begin.")

# TAB 2 — VIEW
with tab2:
    if st.session_state.expenses:
        df = pd.DataFrame(st.session_state.expenses)

        st.dataframe(df, use_container_width=True)

        if st.button("Clear All Data"):
            st.session_state.expenses = []
            st.rerun()
    else:
        st.info("No records yet.")


# TAB 3 — ANALYTICS 
with tab3:
    if st.session_state.expenses:

        df = pd.DataFrame(st.session_state.expenses)
        df["Amount"] = pd.to_numeric(df["Amount"], errors="coerce")
        df["Date_dt"] = pd.to_datetime(df["Date"], errors="coerce")

        df = df.dropna(subset=["Amount"])

        # HIGH LEVEL METRICS
        total_spent = df["Amount"].sum()
        total_transactions = len(df)
        avg_transaction = df["Amount"].mean()
        max_transaction = df["Amount"].max()

        top_category = df.groupby("Category")["Amount"].sum().idxmax()
        top_merchant = df.groupby("Merchant")["Amount"].sum().idxmax()

        col1, col2, col3, col4 = st.columns(4)

        col1.metric("Total Spent", f"${total_spent:,.2f}")
        col2.metric("Transactions", total_transactions)
        col3.metric("Average Spend", f"${avg_transaction:,.2f}")
        col4.metric("Highest Expense", f"${max_transaction:,.2f}")

        st.markdown("---")

        col5, col6 = st.columns(2)
        col5.metric("Top Category", top_category)
        col6.metric("Top Merchant", top_merchant)

        st.markdown("---")

        # CATEGORY DISTRIBUTION
        st.subheader("Spending Distribution by Category")

        category_data = df.groupby("Category")["Amount"].sum().sort_values(ascending=False)

        fig_pie = px.pie(
            values=category_data.values,
            names=category_data.index,
            hole=0.4
        )
        st.plotly_chart(fig_pie, use_container_width=True)

        # TOP MERCHANTS
        st.subheader("Top Merchants")

        merchant_data = df.groupby("Merchant")["Amount"].sum().sort_values(ascending=False).head(10)

        fig_bar = px.bar(
            x=merchant_data.values,
            y=merchant_data.index,
            orientation="h",
            labels={"x": "Amount ($)", "y": "Merchant"}
        )

        st.plotly_chart(fig_bar, use_container_width=True)

        # MONTHLY TREND
        st.subheader("Monthly Spending Trend")

        if df["Date_dt"].notna().sum() > 0:
            df["Month"] = df["Date_dt"].dt.to_period("M")
            monthly = df.groupby("Month")["Amount"].sum()

            fig_month = px.line(
                x=monthly.index.astype(str),
                y=monthly.values,
                markers=True,
                labels={"x": "Month", "y": "Amount ($)"}
            )

            st.plotly_chart(fig_month, use_container_width=True)
        else:
            st.info("Not enough valid date data for monthly trend.")

        # CUMULATIVE SPENDING
        st.subheader("Cumulative Spending")

        df_sorted = df.sort_values("Date_dt")
        df_sorted["Cumulative"] = df_sorted["Amount"].cumsum()

        fig_cum = go.Figure()
        fig_cum.add_trace(go.Scatter(
            x=df_sorted["Date_dt"],
            y=df_sorted["Cumulative"],
            mode="lines+markers"
        ))

        fig_cum.update_layout(
            xaxis_title="Date",
            yaxis_title="Cumulative Amount ($)"
        )

        st.plotly_chart(fig_cum, use_container_width=True)

    else:
        st.info("No data available for analytics.")
