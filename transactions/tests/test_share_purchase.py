from django.test import TestCase, Client
from django.urls import reverse
from decimal import Decimal
from django.contrib.auth import get_user_model
from members.models import Member
from transactions.models import SavingsAccount, Transaction, ShareTransaction

User = get_user_model()

class SharePurchaseDeductFromSavingsTest(TestCase):
    def setUp(self):
        # Create a staff user to act as processor
        self.user = User.objects.create_user(username='tester', password='pass')
        self.user.is_staff = True
        self.user.save()
        self.client = Client()
        self.client.force_login(self.user)

        # Create a member (provide required fields)
        self.member = Member.objects.create(
            member_number='M0001',
            account_number='0000000001',
            first_name='Test',
            last_name='Member',
            date_of_birth='1990-01-01',
            gender='M',
            national_id='NID12345',
            phone='+256700000001',
            address_line1='123 Test St',
            city='Kampala',
            district='Kampala',
            next_of_kin_name='Kin Name',
            next_of_kin_phone='+256700000002',
            next_of_kin_relationship='Spouse',
            membership_status='active'
        )

        # Create a savings account with sufficient balance
        self.savings = SavingsAccount.objects.create(
            account_number='SAV-M0001-REG',
            member=self.member,
            account_type='regular',
            current_balance=Decimal('200000.00'),
            available_balance=Decimal('200000.00'),
            status='active'
        )

    def test_share_purchase_deduct_from_savings_sufficient(self):
        url = reverse('transactions:share_purchase_ajax')
        payload = {
            'member': str(self.member.pk),
            'number_of_shares': '5',
            'price_per_share': '10000',
            'payment_method': 'savings',
            'from_savings_account': str(self.savings.pk),
            'reference_number': 'REF123',
            'notes': 'Test purchase'
        }

        response = self.client.post(url, data=payload, follow=True)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data.get('success'), msg=data)

        # Verify that a share transaction exists
        share_txn = ShareTransaction.objects.filter(member=self.member).first()
        self.assertIsNotNone(share_txn)
        self.assertEqual(share_txn.number_of_shares, 5)
        self.assertEqual(share_txn.total_amount, Decimal('50000'))

        # Verify that a savings withdrawal transaction was created and linked
        withdrawal = Transaction.objects.filter(transaction_type='savings_withdrawal', member=self.member).first()
        self.assertIsNotNone(withdrawal)
        self.assertEqual(withdrawal.amount, Decimal('50000'))
        # Verify the savings account balances decreased
        self.savings.refresh_from_db()
        self.assertEqual(self.savings.current_balance, Decimal('150000.00'))
        self.assertEqual(self.savings.available_balance, Decimal('150000.00'))

        # Verify the share_purchase transaction exists and links to savings account
        share_purchase_txn = Transaction.objects.filter(transaction_type='share_purchase', member=self.member).first()
        self.assertIsNotNone(share_purchase_txn)
        self.assertEqual(share_purchase_txn.amount, Decimal('50000'))
        self.assertEqual(share_purchase_txn.savings_account.pk, self.savings.pk)
