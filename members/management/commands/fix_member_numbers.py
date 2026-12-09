"""
Django management command to assign member numbers to all members
Run with: python manage.py fix_member_numbers
"""

from django.core.management.base import BaseCommand
from members.models import Member


class Command(BaseCommand):
    help = 'Assign member numbers to all members that do not have one'

    def handle(self, *args, **options):
        # Get all members without member numbers
        members_without_numbers = Member.objects.filter(
            member_number__isnull=True
        ) | Member.objects.filter(
            member_number=''
        )
        
        count = members_without_numbers.count()
        
        if count == 0:
            self.stdout.write(self.style.SUCCESS('✅ All members already have member numbers!'))
            return
        
        self.stdout.write(f'Found {count} members without member numbers')
        self.stdout.write('Assigning member numbers...\n')
        
        # Get the last member with a number
        last_member = Member.objects.exclude(
            member_number__isnull=True
        ).exclude(
            member_number=''
        ).order_by('-id').first()
        
        if last_member and last_member.member_number:
            try:
                last_num = int(last_member.member_number.split('-')[1])
                next_num = last_num + 1
            except (ValueError, IndexError):
                next_num = 1
        else:
            next_num = 1
        
        # Assign numbers to members without them
        updated = 0
        for member in members_without_numbers.order_by('id'):
            member_number = f"MEM-{next_num:06d}"
            member.member_number = member_number
            member.save(update_fields=['member_number'])
            self.stdout.write(
                self.style.SUCCESS(f'✅ Assigned {member_number} to {member.get_full_name()}')
            )
            next_num += 1
            updated += 1
        
        self.stdout.write(
            self.style.SUCCESS(f'\n✅ Successfully assigned member numbers to {updated} members!')
        )
        self.stdout.write(f'Next available number: MEM-{next_num:06d}')
