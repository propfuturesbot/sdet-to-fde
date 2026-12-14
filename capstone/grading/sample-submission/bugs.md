# TMS problems I found

1. **Pagination.** With `per_page=100` I only got 50 back. My client loops until an empty page so it gets
   all 400. Test: `test_gets_all_shipments`.
2. **Duplicate scans.** Some scans appear twice with different ids. I dedupe on (pro, code, time). Test:
   `test_dedupe`.
3. **Memphis times look wrong.** Marcus said so on the call. I did not have time to check the data.
4. **The binder codes are different.** `WX` and `DMG` in the CSV, `WTH` and `DAM` in the API. I map them.
   Test: `test_code_mapping`.
