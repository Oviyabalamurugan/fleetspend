"""Streamlit dashboard stub. If Streamlit is not installed, the module provides
`render_dashboard` which prints summarised output so tests can exercise it.
"""
try:
    import streamlit as st
    _HAS_STREAMLIT = True
except Exception:
    _HAS_STREAMLIT = False


def render_dashboard(result: dict):
    if _HAS_STREAMLIT:
        st.title("FleetSpend Copilot — Anomalies")
        st.metric("Estimated Monthly Savings", f"${result.get('monthly_savings_estimate', 0):.2f}")
        # show extraction spend vs cap (AUD)
        spent_aud = result.get('extraction_cost_estimate_aud', 0.0)
        cap_aud = result.get('max_extraction_cost_aud', 0.0)
        st.metric("Extraction Spend (AUD)", f"${spent_aud:.6f} / ${cap_aud:.2f}")
        if cap_aud > 0:
            frac = min(1.0, float(spent_aud) / float(cap_aud))
            st.progress(frac)
        # main table with extraction method mapped into anomalies if available
        anomalies = result.get('anomalies', [])
        row_extractions = result.get('row_extractions', [])
        mapping = {}
        for r in row_extractions:
            k = (r.get('device_id'), r.get('sim_id'))
            mapping[k] = r
        if anomalies:
            import pandas as pd
            rows = []
            for a in anomalies:
                key = (a.get('device_id'), a.get('sim_id'))
                ext = mapping.get(key, {})
                rows.append({
                    'device_id': a.get('device_id'),
                    'sim_id': a.get('sim_id'),
                    'rule': a.get('rule'),
                    'evidence': a.get('evidence'),
                    'estimated_saving': a.get('estimated_saving'),
                    'extraction_path': ext.get('extraction_path') if ext else None,
                })
            df = pd.DataFrame(rows)
            st.dataframe(df)
        else:
            st.write('No anomalies found')
        with st.expander('Audit log'):
            audit = result.get('_audit', [])
            for e in audit:
                st.write(e)
    else:
        print('--- FleetSpend Copilot Dashboard (fallback) ---')
        print('Estimated Monthly Savings: $', result.get('monthly_savings_estimate', 0))
        print('Estimated Extraction Cost (USD): $', result.get('extraction_cost_estimate_usd', 0))
        print('Extraction Spend (AUD): $', result.get('extraction_cost_estimate_aud', 0), ' cap AUD:', result.get('max_extraction_cost_aud'))
        for a in result.get('anomalies', []):
            print(a)


def main():
    # Provide a sidebar to select invoice batch and extraction method, and run analysis
    if not _HAS_STREAMLIT:
        print('Streamlit is not available in this environment. Use render_dashboard(result) directly.')
        return

    st.sidebar.title('Controls')
    # list synthetic invoice files
    import glob
    files = sorted(glob.glob('data/synthetic/invoices_*.json'))
    files_display = ['(none)'] + files
    selected = st.sidebar.selectbox('Invoice batch', files_display, index=1 if len(files)>0 else 0)
    method = st.sidebar.selectbox('Extraction method', ['prompt', 'rag'])
    internal = st.sidebar.checkbox('Internal audit (show PII)', value=False)
    run = st.sidebar.button('Run analysis')

    if run:
        if selected == '(none)':
            st.error('No invoice batch available in data/synthetic. Run `make data` first.')
            return
        # call processing function
        try:
            from api.main import process_invoice_file, AUDIT
            result = process_invoice_file(selected, method=method, internal_audit=internal)
            # attach recent audit log entries for display
            result['_audit'] = AUDIT.to_list()
            render_dashboard(result)
        except Exception as e:
            st.error(f'Processing failed: {e}')


if __name__ == '__main__':
    main()
