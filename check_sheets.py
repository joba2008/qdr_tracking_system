import openpyxl
wb = openpyxl.load_workbook('test/ASM_Yield_Reference.xlsx', read_only=True)
print('Sheet names:', wb.sheetnames)
for name in wb.sheetnames:
    ws = wb[name]
    rows = list(ws.iter_rows(max_row=3, values_only=True))
    print(f'\nSheet: "{name}"')
    print(f'  Header: {rows[0] if rows else "(empty)"}')
    if len(rows) > 1:
        print(f'  Row 1:  {rows[1]}')
    if len(rows) > 2:
        print(f'  Row 2:  {rows[2]}')
wb.close()
