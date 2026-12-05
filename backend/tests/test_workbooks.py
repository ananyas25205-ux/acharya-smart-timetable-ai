import io
import pytest
from openpyxl import load_workbook
from app.workbooks import parse,workbook,pack
from app.scripts.seed_demo import dataset


def test_master_round_trip():
    data=dataset()
    records,errors=parse(workbook("master",data))
    assert not errors
    assert len(records)==sum(map(len,data.values()))


@pytest.mark.parametrize("change",["missing","wrong-header","duplicate","formula","negative","bad-date"])
def test_workbook_errors(change):
    name="Academic_Terms" if change=="bad-date" else "Rooms_and_Labs"
    book=load_workbook(io.BytesIO(workbook(name,dataset())))
    sh=book[name]
    if change=="missing":sh["A2"]=None
    if change=="wrong-header":sh["A1"]="Invalid header"
    if change=="duplicate":sh.append([c.value for c in sh[2]])
    if change=="formula":sh["B2"]="=1+2"
    if change=="negative":sh["E2"]=-1
    if change=="bad-date":sh["D2"]="03/33/2027"
    assert parse(pack(book))[1]
