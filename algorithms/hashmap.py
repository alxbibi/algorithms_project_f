class MyHashMap:
    MAX_LOAD_FACTOR = 0.75

    def __init__(self, capacity=8):
        self.capacity = capacity
        self.size = 0
        self.buckets = [[] for _ in range(capacity)]

    def _index(self, key):
        return hash(key) % self.capacity

    def load_factor(self):
        return self.size / self.capacity

    def _resize(self):
        new_capacity = self.capacity * 2
        new_buckets = [[] for _ in range(new_capacity)]

        for bucket in self.buckets:
          for key, value in bucket:
            new_index = hash(key) % new_capacity
            new_buckets[new_index].append([key, value])

        self.capacity = new_capacity
        self.buckets = new_buckets

    def put(self, key, value):
        idx = self._index(key)
        bucket = self.buckets[idx]

        for i in range(len(bucket)):
          if bucket[i][0] == key:
            bucket[i][1] = value
            return

        bucket.append([key, value])
        self.size += 1

        if self.load_factor() > self.MAX_LOAD_FACTOR:
          self._resize()

    def get(self, key):
        idx = self._index(key)
        bucket = self.buckets[idx]

        for k,v in bucket:
          if k == key:
            return v

        return None

    def contains(self, key):
        idx = self._index(key)
        bucket = self.buckets[idx]

        for k, v in bucket:
          if k == key:
            return True
        return False

    def remove(self, key):
        idx = self._index(key)
        bucket = self.buckets[idx]

        for i in range(len(bucket)):
          if bucket[i][0] == key:
            del bucket[i]
            self.size -= 1
            return True

        return False

    def __len__(self):
        return self.size
