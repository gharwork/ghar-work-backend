from django.db import transaction
from .models import CustomerProfile, WorkerProfile


class ProfileService:
    def __init__(self, user):
        self.user = user

    def set_user_role(self, role):
        if self.user.role_id and self.user.role_id != role.id:
            raise ValueError(f"Role is already set to '{self.user.role.role_key}'.")

        self.user.role = role
        self.user.save(update_fields=["role", "updated_at"])

        return self.user

    # CUSTOMER PROFILE
    @transaction.atomic
    def complete_customer_profile(self, data):
        if not self.user.role or self.user.role.role_key != "customer":
            raise ValueError("User's role is not 'customer'.")

        profile, _ = CustomerProfile.objects.update_or_create(
            user=self.user,
            defaults=data,
        )

        return profile

    @staticmethod
    def get_customer_profile_by_id(profile_id):
        try:
            return CustomerProfile.objects.select_related("user").get(id=profile_id)
        except CustomerProfile.DoesNotExist:
            raise ValueError("Customer profile does not exist.")

    @transaction.atomic
    def update_customer_profile(self,profile_id,data):
        profile = self.get_customer_profile_by_id(profile_id)
        
        if profile.user_id != self.user.id:
            raise PermissionError("You do not have permission to update this profile.")
        
        for field, value in data.items():
            setattr(profile, field, value)
        profile.save(update_fields=list(data.keys()) + ["updated_at"])
        return profile
    
    @transaction.atomic
    def delete_customer_profile(self,profile_id):
        profile = self.get_customer_profile_by_id(profile_id)
        
        if profile.user_id != self.user.id:
            raise PermissionError("You do not have permission to delete this profile.")
        
        profile.delete()
    
    @transaction.atomic
    def complete_worker_profile(self, data):
        if not self.user.role or self.user.role.role_key != "worker":
            raise ValueError("User's role is not 'worker'.")

        data = data.copy()
        categories = data.pop("categories", [])

        profile, _ = WorkerProfile.objects.update_or_create(
            user=self.user,
            defaults=data,
        )

        profile.categories.set(categories)

        return profile
    
    @staticmethod
    def get_worker_profile_by_id(profile_id):
        try:
            return WorkerProfile.objects.select_related("user").get(id=profile_id)
        except WorkerProfile.DoesNotExist:
            raise ValueError("Worker profile does not exist.")
    
    @transaction.atomic
    def update_worker_profile(self, profile_id, data):
        profile = self.get_worker_profile_by_id(profile_id)
        
        if profile.user_id != self.user.id:
            raise PermissionError("You do not have permission to update this profile.")
        
        categories = data.pop("categories", None)
        
        for field, value in data.items():
            setattr(profile, field, value)
        profile.save(update_fields=list(data.keys()) + ["updated_at"])
        
        if categories is not None:
            profile.categories.set(categories)
        
        return profile
    
    @transaction.atomic
    def delete_worker_profile(self,profile_id):
        profile = self.get_worker_profile_by_id(profile_id)
        
        if profile.user_id != self.user.id:
            raise PermissionError("You do not have permission to delete this profile.")
        
        profile.delete()
