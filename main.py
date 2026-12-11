import os
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

Text = Annotated[str, Field(min_length=1)]
Price = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
DATABASE = Path(os.getenv('DATABASE_PATH', 'data/advertisements.sqlite3'))


@contextmanager
def database():
    connection = sqlite3.connect(DATABASE, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.create_function('casefold', 1, str.casefold)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


@asynccontextmanager
async def lifespan(app):
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with database() as db:
        db.execute('''
            CREATE TABLE IF NOT EXISTS advertisements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
                author TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        ''')
    yield


app = FastAPI(title='Объявления купли/продажи', lifespan=lifespan)


class AdvertisementCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    title: Text
    description: Text
    price: Price
    author: Text


class AdvertisementUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    title: Text | None = None
    description: Text | None = None
    price: Price | None = None
    author: Text | None = None

    @model_validator(mode='after')
    def validate_changes(self):
        changes = self.model_dump(exclude_unset=True)
        if not changes or any(value is None for value in changes.values()):
            raise ValueError('Передайте хотя бы одно поле с непустым значением.')
        return self


class Advertisement(AdvertisementCreate):
    id: int
    created_at: datetime


def as_advertisement(row):
    data = dict(row)
    data['price'] = Decimal(data.pop('price_cents')) / 100
    return data


def find_advertisement(db, advertisement_id):
    row = db.execute(
        'SELECT * FROM advertisements WHERE id = ?', (advertisement_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, 'Объявление не найдено.')
    return as_advertisement(row)


@app.post('/advertisement', response_model=Advertisement, status_code=201)
def create_advertisement(advertisement: AdvertisementCreate, response: Response):
    created_at = datetime.now(timezone.utc).isoformat()
    with database() as db:
        cursor = db.execute(
            '''INSERT INTO advertisements
               (title, description, price_cents, author, created_at)
               VALUES (?, ?, ?, ?, ?)''',
            (advertisement.title, advertisement.description,
             int(advertisement.price * 100), advertisement.author, created_at),
        )
        result = find_advertisement(db, cursor.lastrowid)
    response.headers['Location'] = f"/advertisement/{result['id']}"
    return result


@app.get('/advertisement/{advertisement_id}', response_model=Advertisement)
def get_advertisement(advertisement_id: int):
    with database() as db:
        return find_advertisement(db, advertisement_id)


@app.patch('/advertisement/{advertisement_id}', response_model=Advertisement)
def update_advertisement(advertisement_id: int, advertisement: AdvertisementUpdate):
    changes = advertisement.model_dump(exclude_unset=True)
    if 'price' in changes:
        changes['price_cents'] = int(changes.pop('price') * 100)
    assignments = ', '.join(f'{field} = ?' for field in changes)
    with database() as db:
        db.execute(
            f'UPDATE advertisements SET {assignments} WHERE id = ?',
            [*changes.values(), advertisement_id],
        )
        return find_advertisement(db, advertisement_id)


@app.delete('/advertisement/{advertisement_id}', status_code=204)
def delete_advertisement(advertisement_id: int):
    with database() as db:
        cursor = db.execute('DELETE FROM advertisements WHERE id = ?', (advertisement_id,))
        if cursor.rowcount == 0:
            raise HTTPException(404, 'Объявление не найдено.')
    return Response(status_code=204)


@app.get('/advertisement', response_model=list[Advertisement])
def search_advertisements(
    title: str | None = None,
    description: str | None = None,
    author: str | None = None,
    price: Annotated[Price | None, Query()] = None,
    min_price: Annotated[Price | None, Query()] = None,
    max_price: Annotated[Price | None, Query()] = None,
    created_at: date | None = None,
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, 'min_price должна быть не больше max_price.')
    conditions = []
    values = []
    for field, value in (('title', title), ('description', description), ('author', author)):
        if value is not None:
            conditions.append(f'instr(casefold({field}), ?) > 0')
            values.append(value.strip().casefold())
    for operator, value in (('=', price), ('>=', min_price), ('<=', max_price)):
        if value is not None:
            conditions.append(f'price_cents {operator} ?')
            values.append(int(value * 100))
    if created_at is not None:
        conditions.append('substr(created_at, 1, 10) = ?')
        values.append(created_at.isoformat())
    sql = 'SELECT * FROM advertisements'
    if conditions:
        sql += ' WHERE ' + ' AND '.join(conditions)
    sql += ' ORDER BY id'
    with database() as db:
        return [as_advertisement(row) for row in db.execute(sql, values).fetchall()]
