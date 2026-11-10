class MinHeap:
    def __init__(self):
        self.heap = []

    def _sift_up(self, index: int) -> None:
        parent = (index - 1) // 2
        while index > 0 and self.heap[index][0] < self.heap[parent][0]:
            self.heap[index], self.heap[parent] = self.heap[parent], self.heap[index]
            index = parent
            parent = (index - 1) // 2

    def _sift_down(self, index: int) -> None:
        n = len(self.heap)
        while True:
            smallest = index
            left = 2 * index + 1
            right = 2 * index + 2

            if left < n and self.heap[left][0] < self.heap[smallest][0]:
                smallest = left
            if right < n and self.heap[right][0] < self.heap[smallest][0]:
                smallest = right

            if smallest != index:
                self.heap[index], self.heap[smallest] = self.heap[smallest], self.heap[index]
                index = smallest
            else:
                break

    def push(self, priority: float, data: dict) -> None:
        self.heap.append((priority, data))
        self._sift_up(len(self.heap) - 1)

    def pop_min(self) -> tuple | None:
        if not self.heap:
            return None
        if len(self.heap) == 1:
            return self.heap.pop()

        min_item = self.heap[0]
        self.heap[0] = self.heap.pop()
        self._sift_down(0)
        return min_item

    def peek(self) -> tuple | None:
        if not self.heap:
            return None
        return self.heap[0]

    def get_top_k(self, k: int) -> list:
        if k <= 0 or not self.heap:
            return []

        temp_heap = MinHeap()
        temp_heap.heap = list(self.heap)

        result = []
        limit = min(k, len(temp_heap.heap))
        for _ in range(limit):
            item = temp_heap.pop_min()
            if item is not None:
                result.append(item)

        return result

    def __len__(self) -> int:
        return len(self.heap)

    def __bool__(self) -> bool:
        return bool(self.heap)
