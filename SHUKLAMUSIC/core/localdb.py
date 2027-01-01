"""MongoDB ki jagah local file database (motor jaisa interface)."""
import copy
import os
import pickle

DB_FILE = os.getenv("DB_FILE", "localdb.pkl")

if os.path.exists(DB_FILE):
    with open(DB_FILE, "rb") as f:
        _data = pickle.load(f)
else:
    _data = {}


def _save():
    folder = os.path.dirname(DB_FILE)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(DB_FILE + ".tmp", "wb") as f:
        pickle.dump(_data, f)
    os.replace(DB_FILE + ".tmp", DB_FILE)


def _match(doc, query):
    for key, want in (query or {}).items():
        have = doc.get(key)
        if isinstance(want, dict) and any(k.startswith("$") for k in want):
            for op, val in want.items():
                if op == "$exists":
                    ok = (key in doc) == bool(val)
                elif op == "$gt":
                    ok = have is not None and have > val
                elif op == "$lt":
                    ok = have is not None and have < val
                elif op == "$in":
                    ok = have in val
                elif op == "$ne":
                    ok = have != val
                else:
                    raise NotImplementedError(op)
                if not ok:
                    return False
        elif have != want:
            return False
    return True


def _item_matches(item, cond):
    if isinstance(cond, dict) and isinstance(item, dict):
        return _match(item, cond)
    return item == cond


def _apply(doc, update):
    for op, fields in update.items():
        for key, val in fields.items():
            val = copy.deepcopy(val)
            if op == "$set":
                doc[key] = val
            elif op == "$unset":
                doc.pop(key, None)
            elif op == "$inc":
                doc[key] = doc.get(key, 0) + val
            elif op == "$push":
                doc.setdefault(key, []).append(val)
            elif op == "$addToSet":
                items = doc.setdefault(key, [])
                if val not in items:
                    items.append(val)
            elif op == "$pull":
                if key in doc:
                    doc[key] = [i for i in doc[key] if not _item_matches(i, val)]
            else:
                raise NotImplementedError(op)


class _Result:
    def __init__(self, matched=0, modified=0, deleted=0, upserted_id=None):
        self.matched_count = matched
        self.modified_count = modified
        self.deleted_count = deleted
        self.upserted_id = upserted_id
        self.inserted_id = upserted_id


class _Cursor:
    def __init__(self, docs):
        self.docs = docs

    def sort(self, key, direction=1):
        pairs = key if isinstance(key, list) else [(key, direction)]
        for name, way in reversed(pairs):
            self.docs.sort(
                key=lambda d: (d.get(name) is not None, d.get(name) or 0),
                reverse=way == -1,
            )
        return self

    def limit(self, n):
        if n:
            self.docs = self.docs[:n]
        return self

    async def to_list(self, length=None):
        return self.docs[:length] if length else self.docs

    async def __aiter__(self):
        for doc in self.docs:
            yield doc


class _Collection:
    def __init__(self, name):
        self.name = name

    def __getattr__(self, item):
        if item.startswith("__"):
            raise AttributeError(item)
        return _Collection(f"{self.name}.{item}")

    __getitem__ = __getattr__

    @property
    def docs(self):
        return _data.setdefault(self.name, [])

    def find(self, query=None, *args, **kwargs):
        return _Cursor([copy.deepcopy(d) for d in self.docs if _match(d, query)])

    async def find_one(self, query=None, *args, **kwargs):
        for d in self.docs:
            if _match(d, query):
                return copy.deepcopy(d)
        return None

    async def count_documents(self, query=None):
        return sum(1 for d in self.docs if _match(d, query))

    async def insert_one(self, doc):
        doc.setdefault("_id", os.urandom(12).hex())
        self.docs.append(copy.deepcopy(doc))
        _save()
        return _Result(upserted_id=doc["_id"])

    async def update_one(self, query, update, upsert=False):
        for d in self.docs:
            if _match(d, query):
                before = copy.deepcopy(d)
                _apply(d, update)
                if d != before:
                    _save()
                return _Result(matched=1, modified=int(d != before))
        if not upsert:
            return _Result()
        new = {
            k: copy.deepcopy(v)
            for k, v in query.items()
            if not (isinstance(v, dict) and any(x.startswith("$") for x in v))
        }
        new.setdefault("_id", os.urandom(12).hex())
        _apply(new, update)
        self.docs.append(new)
        _save()
        return _Result(upserted_id=new["_id"])

    async def delete_one(self, query):
        for i, d in enumerate(self.docs):
            if _match(d, query):
                del self.docs[i]
                _save()
                return _Result(deleted=1)
        return _Result()


class _Database:
    def __init__(self, name):
        self._name = name

    def __getattr__(self, item):
        if item.startswith("__"):
            raise AttributeError(item)
        return _Collection(f"{self._name}.{item}")

    __getitem__ = __getattr__

    async def command(self, name, *args, **kwargs):
        cols = [v for k, v in _data.items() if k.startswith(self._name + ".")]
        size = os.path.getsize(DB_FILE) if os.path.exists(DB_FILE) else 0
        return {
            "dataSize": size,
            "storageSize": size,
            "collections": len(cols),
            "objects": sum(len(c) for c in cols),
        }


class AsyncIOMotorClient:
    def __init__(self, *args, **kwargs):
        pass

    def __getattr__(self, item):
        if item.startswith("__"):
            raise AttributeError(item)
        return _Database(item)

    __getitem__ = __getattr__
