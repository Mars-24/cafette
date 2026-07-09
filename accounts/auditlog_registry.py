from auditlog.registry import auditlog
from .models import *

auditlog.register(Permission)
auditlog.register(CustomUser)
auditlog.register(Profile)
auditlog.register(UserOrganizationRole)
auditlog.register(UserInvitation)