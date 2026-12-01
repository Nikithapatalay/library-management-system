from django.shortcuts import render
from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import viewsets, filters, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .models import Book, Member, Borrow
from .serializers import BookSerializer, MemberSerializer, BorrowSerializer


class BookViewSet(viewsets.ModelViewSet):
    queryset = Book.objects.all()
    serializer_class = BookSerializer
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'author', 'isbn']
    ordering_fields = ['title', 'author', 'copies_available']


class MemberViewSet(viewsets.ModelViewSet):
    queryset = Member.objects.all()
    serializer_class = MemberSerializer
    filter_backends = [filters.SearchFilter]
    search_fields = ['name', 'email']


class BorrowViewSet(viewsets.ModelViewSet):
    queryset = Borrow.objects.select_related('book', 'member')
    serializer_class = BorrowSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        returned = self.request.query_params.get('returned')
        if returned in ('true', 'false'):
            qs = qs.filter(returned=(returned == 'true'))
        return qs

    def perform_create(self, serializer):
        with transaction.atomic():
            book = Book.objects.select_for_update().get(
                pk=serializer.validated_data['book'].pk
            )
            if book.copies_available < 1:
                raise ValidationError({'book': 'No copies available.'})
            book.copies_available -= 1
            book.save()
            due = serializer.validated_data.get('due_date') or (
                timezone.now().date() + timedelta(days=14)
            )
            serializer.save(due_date=due)

    @action(detail=True, methods=['post'], url_path='return')
    def return_book(self, request, pk=None):
        with transaction.atomic():
            borrow = get_object_or_404(Borrow.objects.select_for_update(), pk=pk)
            if borrow.returned:
                return Response({'detail': 'Already returned.'},
                                status=status.HTTP_400_BAD_REQUEST)
            borrow.returned = True
            borrow.save()
            book = borrow.book
            book.copies_available += 1
            book.save()
        return Response(self.get_serializer(borrow).data)