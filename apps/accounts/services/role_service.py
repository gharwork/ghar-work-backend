class RoleService:
    def __init__(self, user):
        self.user = user

    def set_user_role(self, role):
        if self.user.role_id:
            raise ValueError(f"Role is already set to '{self.user.role.role_key}'.")
        self.user.role = role
        self.user.save(update_fields=["role", "updated_at"])
        return self.user