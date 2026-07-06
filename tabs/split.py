import streamlit as st
import pandas as pd
from datetime import datetime
import utils

def calculate_split_balances(df_split):
    # 各メンバーの支払額と負担額の差額を計算するロジック
    balances = {}
    
    for _, row in df_split.iterrows():
        total = float(row['total_amount'])
        payer = str(row['paid_by']).strip()
        parts = [p.strip() for p in str(row['participants']).split(",") if p.strip()]
        
        if not parts:
            continue
            
        share = total / len(parts)
        
        # 建て替えた人のプラス分
        balances[payer] = balances.get(payer, 0.0) + total
        
        # 参加者のマイナス分（負担額）
        for p in parts:
            balances[p] = balances.get(p, 0.0) - share
            
    return balances

def resolve_debts(balances):
    # 誰が誰にいくら払うべきかの清算リストを生成
    debtors = []  # 払う必要がある人 (残高がマイナス)
    creditors = [] # もらう権利がある人 (残高がプラス)
    
    for name, bal in balances.items():
        if bal < -0.1:
            debtors.append({'name': name, 'amount': -bal})
        elif bal > 0.1:
            creditors.append({'name': name, 'amount': bal})
            
    transactions = []
    
    while debtors and creditors:
        d = debtors[0]
        c = creditors[0]
        
        amount = min(d['amount'], c['amount'])
        if amount > 0:
            transactions.append({
                'from': d['name'],
                'to': c['name'],
                'amount': int(round(amount))
            })
            
        d['amount'] -= amount
        c['amount'] -= amount
        
        if d['amount'] <= 0.1:
            debtors.pop(0)
        if c['amount'] <= 0.1:
            creditors.pop(0)
            
    return transactions

def render():
    st.header("割り勘・精算センター")
    
    df_trips = utils.load_cached_data("trips")
    if df_trips.empty:
        st.warning("旅行プロジェクトがありません。")
        return
        
    active_trips = df_trips[df_trips['status'].isin(['Active', 'Planning'])]
    if active_trips.empty:
        st.warning("進行中または計画中の旅行がありません。")
        return
        
    trip_options = active_trips.set_index('trip_id')['trip_name'].to_dict()
    selected_trip_id = st.selectbox("対象旅行", list(trip_options.keys()), format_func=lambda x: str(trip_options[x]), key="split_trip_sel")
    
    tab1, tab2 = st.tabs(["割り勘データの登録", "精算状況・差額精算"])
    
    with tab1:
        st.subheader("新規グループ支出の割当")
        with st.form("split_expense_form"):
            item_name = st.text_input("品目・店名（例: レンタカー代、夕食代）")
            total_amount = st.number_input("支払総額", min_value=0, step=1000)
            
            c1, c2 = st.columns(2)
            exp_date = c1.date_input("支出日", value=datetime.today())
            paid_by = c2.text_input("建て替えた人の名前")
            
            participants_str = st.text_input("参加者の名前（カンマ区切り、例: 自分, 友人A, 友人B）")
            my_name_in_app = st.text_input("この中で「自分」に該当する表示名（個人支出への連携用）", value="自分")
            
            st.caption("※ 参加者に上記で指定した自分の名前が含まれている場合、自動的に個人支出の台帳にも自身の負担分が同期されます。")
            
            if st.form_submit_button("割り勘を記録"):
                if item_name and total_amount > 0 and paid_by and participants_str:
                    utils.add_shared_expense(selected_trip_id, exp_date, item_name, total_amount, paid_by, participants_str, my_name_in_app)
                else:
                    st.error("入力不備があります。すべての項目を入力してください。")
                    
    with tab2:
        st.subheader("現在の貸し借り状況")
        df_shared = utils.load_cached_data("shared_expenses")
        
        if df_shared.empty:
            st.info("割り勘データがありません。")
            return
            
        # 対象旅行かつ未精算のデータに絞り込む
        df_filtered = df_shared[(df_shared['trip_id'] == selected_trip_id) & (df_shared['status'] == "Unsettled")]
        
        if df_filtered.empty:
            st.success("現在、未精算の割り勘データはありません。すべての精算が完了しています。")
        else:
            st.markdown("### 未精算の支出一覧")
            st.dataframe(df_filtered[['expense_date', 'item_name', 'total_amount', 'paid_by', 'participants']], use_container_width=True, hide_index=True)
            
            # 各個人の残高精算ロジック実行
            balances = calculate_split_balances(df_filtered)
            transactions = resolve_debts(balances)
            
            st.markdown("### 精算方法（差額の移動）")
            if not transactions:
                st.info("計算上の差額がありません。")
            else:
                for tx in transactions:
                    st.info(f"**{tx['from']}** さんは **{tx['to']}** さんへ **¥{tx['amount']:,}** 支払ってください。")
                    
            st.markdown("---")
            if st.button("この旅行の未精算データをすべて精算済みにする"):
                utils.settle_all_shared_expenses(selected_trip_id)
