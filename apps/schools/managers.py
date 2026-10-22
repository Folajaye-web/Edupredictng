"""
Multi-Tenant School Queryset and Manager for Strict Data Isolation
"""

from django.db import models


class SchoolIsolatedQuerySet(models.QuerySet):
    """
    QuerySet that provides explicit school-filtering methods.
    Ensures every query can be constrained to a single authorized school.
    """

    def for_school(self, school):
        """Filter records belonging exclusively to the specified school."""
        if not school:
            return self.none()
        return self.filter(school=school)

    def active_schools_only(self):
        """Filter records belonging only to schools that have active status."""
        return self.filter(school__is_active=True)


class SchoolIsolatedManager(models.Manager):
    """
    Model manager providing school-isolated querysets.
    """

    def get_queryset(self):
        return SchoolIsolatedQuerySet(self.model, using=self._db)

    def for_school(self, school):
        """Return a queryset scoped strictly to the specified school."""
        return self.get_queryset().for_school(school)

    def active_schools_only(self):
        return self.get_queryset().active_schools_only()
