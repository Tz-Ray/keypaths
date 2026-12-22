from __future__ import annotations

from abc import ABC, abstractmethod


class Edge(ABC):
    """A lossy public transform: ordered candidates in both directions.

    Every step of a walk is an O(1)/O(log n) table lookup; the graph the
    edges imply is never materialized.
    """

    name: str

    @abstractmethod
    def forward(self, value: str) -> tuple[str, ...]:
        """Plaintext-side value -> ordered ciphertext-side candidates."""

    @abstractmethod
    def backward(self, value: str) -> tuple[str, ...]:
        """Ciphertext-side value -> ordered plaintext-side candidates."""


class ReversedEdge(Edge):
    """The same table walked the other way (zh>en is en>zh reversed)."""

    def __init__(self, inner: Edge, name: str) -> None:
        self._inner = inner
        self.name = name

    def forward(self, value: str) -> tuple[str, ...]:
        return self._inner.backward(value)

    def backward(self, value: str) -> tuple[str, ...]:
        return self._inner.forward(value)
