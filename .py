# agri_streamlit_app.py
import streamlit as st
import pandas as pd
import numpy as np
import sqlite3
import uuid
import datetime
import altair as alt
import json
from pathlib import Path

# -----------------------------
# Config / DB helpers
# -----------------------------
DB_PATH = Path("agri_app_data.db")

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    return conn

def init_db():
    conn = get_conn()
    cur = conn.cursor()
    # Crops table: stores per-crop expense/income rows
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS crops (
            id TEXT PRIMARY KEY,
            crop_name TEXT,
            maintenance REAL,
            labour REAL,
            fertilizer REAL,
            seed REAL,
            other_cost REAL,
            total_expense REAL,
            income REAL,
            profit_loss REAL,
            owner TEXT,
            created_at TEXT
        )
        """
    )
    # Marketplace listings
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS listings (
            id TEXT PRIMARY KEY,
            crop_id TEXT,
            seller TEXT,
            quantity REAL,
            unit TEXT,
            price_per_unit REAL,
            description TEXT,
            listed_at TEXT
        )
        """
    )
    # Purchase requests
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS purchase_requests (
            id TEXT PRIMARY KEY,
            listing_id TEXT,
            buyer TEXT,
            quantity REAL,
            message TEXT,
            status TEXT,
            requested_at TEXT
        )
        """
    )
    # Government schemes
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS schemes (
            id TEXT PRIMARY KEY,
            title TEXT,
            description TEXT,
            source TEXT,
            created_at TEXT
        )
        """
    )
    # Products catalog (fertilizers/seeds/tools)
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS products (
            id TEXT PRIMARY KEY,
            name TEXT,
            category TEXT,
            details TEXT,
            price REAL,
            available INTEGER,
            added_at TEXT
        )
        """
    )
    conn.commit()
    conn.close()

def df_from_table(table_name):
    conn = get_conn()
    try:
        df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
    except Exception:
        df = pd.DataFrame()
    conn.close()
    return df

def insert_row(table, row_dict):
    conn = get_conn()
    df = pd.DataFrame([row_dict])
    df.to_sql(table, conn, if_exists="append", index=False)
    conn.close()

def delete_table(table):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(f"DELETE FROM {table}")
    conn.commit()
    conn.close()

# init DB
init_db()

# -----------------------------
# Session-state DataFrames (loaded from DB)
# -----------------------------
if "crops" not in st.session_state:
    st.session_state.crops = df_from_table("crops")
if "listings" not in st.session_state:
    st.session_state.listings = df_from_table("listings")
if "requests" not in st.session_state:
    st.session_state.requests = df_from_table("purchase_requests")
if "schemes" not in st.session_state:
    st.session_state.schemes = df_from_table("schemes")
if "products" not in st.session_state:
    st.session_state.products = df_from_table("products")

# Simple mock "user" (in production integrate auth). Let user type their name.
st.sidebar.title("🔧 App Controls")
user_name = st.sidebar.text_input("Your Name (for entries)", value="Farmer_1")
st.sidebar.markdown("---")
nav = st.sidebar.radio("Navigate", [
    "Home", "Add Crop", "My Crops", "Marketplace", "Purchase Requests", "Government Schemes",
    "Products Catalog", "Analytics", "Admin"
])

st.sidebar.markdown("---")
if st.sidebar.button("Export My Crops (JSON)"):
    # export current user's crops
    df = st.session_state.crops
    if not df.empty:
        user_df = df[df["owner"] == user_name]
        if user_df.empty:
            st.sidebar.info("You have no crops to export.")
        else:
            payload = user_df.to_json(orient="records", date_format="iso")
            st.sidebar.download_button("Download JSON", data=payload, file_name=f"{user_name}_crops.json", mime="application/json")
    else:
        st.sidebar.info("No crop data present.")

# -----------------------------
# Helper UI components
# -----------------------------
def money(x):
    try:
        return f"₹{float(x):,.2f}"
    except Exception:
        return x

def numeric_inputs_row(prefix=""):
    maintenance = st.number_input(prefix + "Maintenance Cost (₹)", min_value=0.0, step=100.0, format="%.2f")
    labour = st.number_input(prefix + "Labour Cost (₹)", min_value=0.0, step=100.0, format="%.2f")
    fertilizer = st.number_input(prefix + "Fertilizer Cost (₹)", min_value=0.0, step=100.0, format="%.2f")
    seed = st.number_input(prefix + "Seed Cost (₹)", min_value=0.0, step=100.0, format="%.2f")
    other = st.number_input(prefix + "Other Cost (₹)", min_value=0.0, step=100.0, format="%.2f")
    income = st.number_input(prefix + "Income from Selling Crop (₹)", min_value=0.0, step=100.0, format="%.2f")
    return maintenance, labour, fertilizer, seed, other, income

# -----------------------------
# Pages
# -----------------------------
st.title("🌾 Agriculture Maintenance & Marketplace")

if nav == "Home":
    st.markdown("### Welcome")
    st.write("This app helps farmers record detailed crop costs, view neat reports, browse gov schemes & products, and list crops to sell.")
    st.markdown("**Data storage:** Stored locally in a lightweight SQLite DB and loaded into pandas DataFrames for display (no Excel files).")
    st.markdown("---")

    # Summary cards
    total_crops = len(st.session_state.crops) if not st.session_state.crops.empty else 0
    total_listings = len(st.session_state.listings) if not st.session_state.listings.empty else 0
    total_requests = len(st.session_state.requests) if not st.session_state.requests.empty else 0

    c1, c2, c3 = st.columns(3)
    c1.metric("Total Crop Records", total_crops)
    c2.metric("Active Listings", total_listings)
    c3.metric("Purchase Requests", total_requests)

    st.markdown("### Recent entries")
    if not st.session_state.crops.empty:
        recent = st.session_state.crops.sort_values("created_at", ascending=False).head(5)
        st.table(recent[["crop_name","owner","income","total_expense","profit_loss","created_at"]].assign(
            income=lambda df: df["income"].apply(money),
            total_expense=lambda df: df["total_expense"].apply(money),
            profit_loss=lambda df: df["profit_loss"].apply(money)
        ))
    else:
        st.info("No crop records yet. Use 'Add Crop' to start.")

elif nav == "Add Crop":
    st.header("➕ Add Crop Data (Costs & Income)")
    with st.form("add_crop_form", clear_on_submit=True):
        crop_name = st.text_input("Crop Name", value="")
        maintenance, labour, fertilizer, seed, other, income = numeric_inputs_row()
        submitted = st.form_submit_button("Save Crop Data")

        if submitted:
            if crop_name.strip() == "":
                st.error("Please provide a crop name.")
            else:
                total_expense = float(maintenance + labour + fertilizer + seed + other)
                profit_loss = float(income - total_expense)
                row = {
                    "id": str(uuid.uuid4()),
                    "crop_name": crop_name.strip(),
                    "maintenance": float(maintenance),
                    "labour": float(labour),
                    "fertilizer": float(fertilizer),
                    "seed": float(seed),
                    "other_cost": float(other),
                    "total_expense": float(total_expense),
                    "income": float(income),
                    "profit_loss": float(profit_loss),
                    "owner": user_name,
                    "created_at": datetime.datetime.utcnow().isoformat(),
                }
                insert_row("crops", row)
                # reload
                st.session_state.crops = df_from_table("crops")
                st.success(f"Crop data for '{crop_name}' saved successfully!")
                st.experimental_rerun()

elif nav == "My Crops":
    st.header("📋 My Crop Records")
    df = st.session_state.crops
    if df.empty:
        st.info("No crop records available yet.")
    else:
        user_df = df[df["owner"] == user_name] if "owner" in df.columns else df
        st.subheader(f"Showing {len(user_df)} records for '{user_name}'")
        # Format neatly
        display_df = user_df.copy()
        numeric_cols = ["maintenance","labour","fertilizer","seed","other_cost","total_expense","income","profit_loss"]
        for c in numeric_cols:
            if c in display_df.columns:
                display_df[c] = display_df[c].apply(lambda x: f"₹{float(x):,.2f}")
        display_df = display_df.rename(columns={
            "crop_name":"Crop",
            "owner":"Owner",
            "created_at":"Created At"
        })
        st.dataframe(display_df[["Crop","maintenance","labour","fertilizer","seed","other_cost","total_expense","income","profit_loss","Created At"]].rename(columns={
            "maintenance":"Maintenance",
            "labour":"Labour",
            "fertilizer":"Fertilizer",
            "seed":"Seed",
            "other_cost":"Other Cost",
            "total_expense":"Total Expense",
            "income":"Income",
            "profit_loss":"Profit/Loss"
        }), use_container_width=True)

        # Summary numbers
        st.markdown("### Summary for your crops")
        total_income = user_df["income"].astype(float).sum()
        total_expense = user_df["total_expense"].astype(float).sum()
        total_profit = user_df["profit_loss"].astype(float).sum()
        a,b,c = st.columns(3)
        a.metric("Total Income", f"₹{total_income:,.2f}")
        b.metric("Total Expenses", f"₹{total_expense:,.2f}")
        c.metric("Overall Profit/Loss", f"₹{total_profit:,.2f}")

        # Option to list a crop on marketplace
        st.markdown("---")
        st.subheader("List a crop for sale")
        with st.form("list_form"):
            if user_df.empty:
                st.info("No crop records to list. Add a crop first.")
            else:
                # choose one of user's crops
                choice = st.selectbox("Select a crop to list", user_df["crop_name"].unique())
                quantity = st.number_input("Quantity to list (numeric)", min_value=0.0, step=1.0, format="%.2f")
                unit = st.selectbox("Unit", ["kg","quintal","tonne","bags","units"])
                price_per_unit = st.number_input("Price per unit (₹)", min_value=0.0, step=1.0, format="%.2f")
                desc = st.text_area("Short description / quality / pickup location")
                list_submit = st.form_submit_button("Create Listing")
                if list_submit:
                    # find any crop id for that name owned by user (first one)
                    crop_row = user_df[user_df["crop_name"]==choice].iloc[0]
                    listing = {
                        "id": str(uuid.uuid4()),
                        "crop_id": crop_row["id"],
                        "seller": user_name,
                        "quantity": float(quantity),
                        "unit": unit,
                        "price_per_unit": float(price_per_unit),
                        "description": desc,
                        "listed_at": datetime.datetime.utcnow().isoformat(),
                    }
                    insert_row("listings", listing)
                    st.session_state.listings = df_from_table("listings")
                    st.success("Listing created and visible in Marketplace.")

elif nav == "Marketplace":
    st.header("🛒 Marketplace — Buy / Sell Crops")
    listings = st.session_state.listings
    if listings.empty:
        st.info("No active listings. Sellers can add listings from 'My Crops'.")
    else:
        # show listings with formatting
        listings_display = listings.copy()
        listings_display["price"] = listings_display.apply(lambda r: f"₹{float(r['price_per_unit']):,.2f} / {r['unit']}", axis=1)
        listings_display["quantity_display"] = listings_display.apply(lambda r: f"{r['quantity']} {r['unit']}", axis=1)
        st.dataframe(listings_display[["crop_id","seller","quantity_display","price","description","listed_at"]].rename(columns={
            "crop_id":"Crop ID",
            "seller":"Seller",
            "description":"Description",
            "listed_at":"Listed At"
        }), use_container_width=True)

        st.markdown("### Request to buy a listing")
        with st.form("buy_form", clear_on_submit=True):
            chosen = st.selectbox("Choose listing ID", listings["id"].tolist())
            buyer_qty = st.number_input("Quantity you want to buy", min_value=0.0, step=1.0, format="%.2f")
            buyer_msg = st.text_area("Message to seller / pickup details")
            buy_submit = st.form_submit_button("Send Purchase Request")
            if buy_submit:
                req = {
                    "id": str(uuid.uuid4()),
                    "listing_id": chosen,
                    "buyer": user_name,
                    "quantity": float(buyer_qty),
                    "message": buyer_msg,
                    "status": "pending",
                    "requested_at": datetime.datetime.utcnow().isoformat()
                }
                insert_row("purchase_requests", req)
                st.session_state.requests = df_from_table("purchase_requests")
                st.success("Purchase request sent. Seller will see it under 'Purchase Requests'.")

elif nav == "Purchase Requests":
    st.header("📩 Purchase Requests (incoming & outgoing)")
    df_req = st.session_state.requests
    if df_req.empty:
        st.info("No purchase requests yet.")
    else:
        # show requests
        st.subheader("All requests")
        st.dataframe(df_req, use_container_width=True)

        # If user is a seller, show requests for their listings
        st.markdown("---")
        st.subheader("Requests related to me")
        # join with listings to identify seller
        listings = st.session_state.listings
        merged = df_req.merge(listings, left_on="listing_id", right_on="id", how="left", suffixes=("","_listing"))
        # for convenience, show open requests where seller==user
        my_incoming = merged[merged["seller"]==user_name] if not merged.empty else pd.DataFrame()
        my_outgoing = df_req[df_req["buyer"]==user_name] if not df_req.empty else pd.DataFrame()

        if not my_incoming.empty:
            st.markdown("**Incoming requests (for your listings)**")
            st.dataframe(my_incoming[["id","listing_id","buyer","quantity","message","status","requested_at","seller","price_per_unit"]].rename(columns={
                "id":"Request ID",
                "buyer":"Buyer",
                "quantity":"Qty",
                "status":"Status",
                "requested_at":"Requested At",
                "price_per_unit":"Price/Unit"
            }), use_container_width=True)

            # allow seller to mark accepted/declined
            with st.form("respond_form"):
                req_to_respond = st.selectbox("Select Request ID to respond", my_incoming["id"].tolist())
                decision = st.selectbox("Decision", ["accept","decline"])
                note = st.text_area("Optional note to buyer")
                respond = st.form_submit_button("Submit Response")
                if respond:
                    # update status in DB
                    conn = get_conn()
                    cur = conn.cursor()
                    new_status = "accepted" if decision=="accept" else "declined"
                    cur.execute("UPDATE purchase_requests SET status=? WHERE id=?", (new_status, req_to_respond))
                    conn.commit()
                    conn.close()
                    st.session_state.requests = df_from_table("purchase_requests")
                    st.success(f"Request {req_to_respond} marked {new_status}.")
                    st.experimental_rerun()
        else:
            st.info("No incoming requests for your listings.")

        if not my_outgoing.empty:
            st.markdown("**Your outgoing requests**")
            st.dataframe(my_outgoing, use_container_width=True)

elif nav == "Government Schemes":
    st.header("🏛️ Government Agriculture Schemes")
    st.markdown("Browse schemes useful for farmers. Admins (or you) can add/edit schemes below.")
    schemes_df = st.session_state.schemes
    if schemes_df.empty:
        st.info("No schemes added yet. Use the form below to add scheme information.")
    else:
        st.dataframe(schemes_df[["title","description","source","created_at"]].rename(columns={
            "title":"Title","description":"Description","source":"Source","created_at":"Added At"
        }), use_container_width=True)
    st.markdown("### Add a new scheme")
    with st.form("add_scheme"):
        title = st.text_input("Scheme title")
        desc = st.text_area("Description")
        source = st.text_input("Source / link")
        add_scheme = st.form_submit_button("Add Scheme")
        if add_scheme:
            if title.strip()=="":
                st.error("Provide title")
            else:
                scheme = {
                    "id": str(uuid.uuid4()),
                    "title": title.strip(),
                    "description": desc.strip(),
                    "source": source.strip(),
                    "created_at": datetime.datetime.utcnow().isoformat()
                }
                insert_row("schemes", scheme)
                st.session_state.schemes = df_from_table("schemes")
                st.success("Scheme added.")

elif nav == "Products Catalog":
    st.header("🧾 Agriculture Products — Seeds / Fertilizers / Tools")
    prod = st.session_state.products
    if prod.empty:
        st.info("No products in catalog yet. Add below.")
    else:
        display = prod.copy()
        display["available"] = display["available"].apply(lambda x: "Yes" if int(x) else "No")
        display["price"] = display["price"].apply(lambda x: f"₹{float(x):,.2f}")
        st.dataframe(display[["name","category","details","price","available","added_at"]].rename(columns={
            "name":"Name","category":"Category","details":"Details","price":"Price","available":"Available","added_at":"Added At"
        }), use_container_width=True)

    st.markdown("### Add product to catalog")
    with st.form("add_product"):
        pname = st.text_input("Product Name")
        pcat = st.selectbox("Category", ["Seed","Fertilizer","Tool","Pesticide","Other"])
        pdetails = st.text_area("Details / Instructions")
        pprice = st.number_input("Price (₹)", min_value=0.0, format="%.2f")
        pavail = st.checkbox("Available now?", value=True)
        add_p = st.form_submit_button("Add Product")
        if add_p:
            if pname.strip()=="":
                st.error("Provide product name")
            else:
                pr = {
                    "id": str(uuid.uuid4()),
                    "name": pname.strip(),
                    "category": pcat,
                    "details": pdetails.strip(),
                    "price": float(pprice),
                    "available": 1 if pavail else 0,
                    "added_at": datetime.datetime.utcnow().isoformat()
                }
                insert_row("products", pr)
                st.session_state.products = df_from_table("products")
                st.success("Product added to catalog.")

elif nav == "Analytics":
    st.header("📊 Analytics & Charts")
    df = st.session_state.crops
    if df.empty:
        st.info("No crop data for analytics yet.")
    else:
        # convert numeric columns
        numeric_cols = ["income","total_expense","profit_loss"]
        for c in numeric_cols:
            df[c] = df[c].astype(float)
        # Profit per crop (aggregate by crop_name)
        agg = df.groupby("crop_name").agg({
            "income":"sum",
            "total_expense":"sum",
            "profit_loss":"sum"
        }).reset_index().rename(columns={"crop_name":"Crop"})
        st.subheader("Profit / Loss by Crop")
        st.dataframe(agg.assign(
            income=lambda d: d["income"].apply(money),
            total_expense=lambda d: d["total_expense"].apply(money),
            profit_loss=lambda d: d["profit_loss"].apply(money)
        ))
        # Chart
        chart = alt.Chart(agg).transform_fold(
            ["income","total_expense","profit_loss"],
            as_=["Metric","Value"]
        ).mark_bar().encode(
            x=alt.X("Crop:N", sort="-y"),
            y=alt.Y("Value:Q"),
            color="Metric:N",
            column="Metric:N"
        )
        st.altair_chart(chart, use_container_width=True)

elif nav == "Admin":
    st.header("🛠️ Admin / Maintenance")
    st.markdown("Danger zone: small tools to manage local DB (use with care).")
    if st.checkbox("Show raw DB tables (danger)"):
        st.subheader("crops")
        st.write(st.session_state.crops)
        st.subheader("listings")
        st.write(st.session_state.listings)
        st.subheader("purchase_requests")
        st.write(st.session_state.requests)
        st.subheader("schemes")
        st.write(st.session_state.schemes)
        st.subheader("products")
        st.write(st.session_state.products)

    st.markdown("---")
    st.subheader("Reset / Clear Options")
    if st.button("Clear ALL data (crops + listings + requests + schemes + products)"):
        delete_table("crops")
        delete_table("listings")
        delete_table("purchase_requests")
        delete_table("schemes")
        delete_table("products")
        # reload
        st.session_state.crops = df_from_table("crops")
        st.session_state.listings = df_from_table("listings")
        st.session_state.requests = df_from_table("purchase_requests")
        st.session_state.schemes = df_from_table("schemes")
        st.session_state.products = df_from_table("products")
        st.success("All data cleared (irreversible).")
        st.experimental_rerun()

# end of app
