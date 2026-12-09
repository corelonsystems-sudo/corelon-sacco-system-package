from django.contrib.auth.models import AbstractUser
from django.db import models

class User(AbstractUser):
    ROLE_CHOICES = [
        ('admin', 'SACCO Administrator'),
        ('manager', 'SACCO Manager'),
        ('accountant', 'Accountant'),
        ('loan_officer', 'Loan Officer'),
        ('teller', 'Teller/Cashier'),
        ('member_services', 'Member Services Officer'),
        ('auditor', 'Internal Auditor'),
        ('board_member', 'Board Member'),
        ('member', 'SACCO Member'),
    ]
    
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='member')
    phone = models.CharField(max_length=15, blank=True)
    employee_id = models.CharField(max_length=20, unique=True, blank=True, null=True)
    department = models.CharField(max_length=50, blank=True)
    is_active_employee = models.BooleanField(default=True)
    must_change_password = models.BooleanField(default=False, help_text="Force password change on next login")
    date_joined = models.DateField(auto_now_add=True)
    profile_picture = models.ImageField(upload_to='profile_pics/', blank=True, null=True)
    
    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.get_role_display()})"
    
    def get_full_name(self):
        return f"{self.first_name} {self.last_name}".strip()
    
    class Meta:
        db_table = 'accounts_user'
