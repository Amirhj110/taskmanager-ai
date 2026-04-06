from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from .models import Task
from .serializers import TaskSerializer
import pandas as pd
from django.utils import timezone
from datetime import timedelta

class TaskViewSet(viewsets.ModelViewSet):
    serializer_class = TaskSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        return Task.objects.filter(user=self.request.user).order_by('-created_at')
    
    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
    
    @action(detail=False, methods=['get'])
    def analytics(self, request):
        tasks = self.get_queryset()
        df = pd.DataFrame(list(tasks.values('id', 'due_date', 'priority', 'status', 'created_at')))
        
        if df.empty:
            return Response({
                'total_tasks': 0,
                'completed': 0,
                'pending': 0,
                'overdue': 0,
                'priority_breakdown': {},
                'completion_rate': 0.0
            })
        
        total = len(df)
        completed = len(df[df['status'] == 'C'])
        pending = total - completed
        
        today = timezone.now().date()
        df['due_date'] = pd.to_datetime(df['due_date']).dt.date
        overdue = len(df[(df['due_date'] < today) & (df['status'] != 'C')])
        
        priority_breakdown = df['priority'].value_counts().to_dict()
        completion_rate = (completed / total * 100) if total else 0
        
        return Response({
            'total_tasks': total,
            'completed': completed,
            'pending': pending,
            'overdue': overdue,
            'priority_breakdown': priority_breakdown,
            'completion_rate': round(completion_rate, 2)
        })
    
    @action(detail=False, methods=['get'])
    def next_task(self, request):
        pending_tasks = self.get_queryset().filter(status='P')
        
        if not pending_tasks:
            return Response({'message': 'No pending tasks!'})
        
        df = pd.DataFrame(list(pending_tasks.values('id', 'title', 'due_date', 'priority')))
        df['due_date'] = pd.to_datetime(df['due_date']).dt.date
        today = timezone.now().date()
        
        priority_score = {'H': 10, 'M': 5, 'L': 1}
        df['score'] = df['priority'].map(priority_score)
        df['days_until_due'] = (df['due_date'] - today).dt.days
        df['urgency'] = df['days_until_due'].apply(lambda x: 20 if x < 0 else max(0, 10 - x))
        df['total_score'] = df['score'] + df['urgency']
        
        best_task_row = df.sort_values('total_score', ascending=False).iloc[0]
        task = pending_tasks.get(id=best_task_row['id'])
        serializer = self.get_serializer(task)
        
        return Response({
            'next_task': serializer.data,
            'reason': f"Priority {task.get_priority_display()}, due on {task.due_date}"
        })