"""Small reusable paginator for source and graph result lists."""
import streamlit as st


def paginated_items(items, *, key, page_size):
    if not items:
        return []
    pages = max(1, (len(items) + page_size - 1) // page_size)
    page_key = f"{key}_page"
    page = max(0, min(st.session_state.get(page_key, 0), pages - 1))
    if pages > 1:
        previous, status, following = st.columns([1, 2, 1])
        if previous.button("← Previous", key=f"{key}_previous", disabled=page == 0, use_container_width=True):
            st.session_state[page_key] = page - 1
            st.rerun()
        start = page * page_size
        end = min(start + page_size, len(items))
        status.markdown(f"<div class='pagination-status'>Page {page + 1} of {pages} · {start + 1}–{end} of {len(items)}</div>", unsafe_allow_html=True)
        if following.button("Next →", key=f"{key}_next", disabled=page >= pages - 1, use_container_width=True):
            st.session_state[page_key] = page + 1
            st.rerun()
    else:
        st.caption(f"Showing {len(items)} result(s)")
        start = 0
    return items[start:start + page_size]
