from django.db.models import Case, IntegerField, Value, When
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.common.custom_pagination import StandardResultsPagination
from apps.job_listings.models import JobListing
from apps.job_listings.services.marketplace_service import JobMarketService
from apps.profiles.directory_serializers import DirectoryCategorySerializer
from apps.profiles.models import WorkerProfile
from apps.profiles.services.directory_service import DirectoryService


class HomeDirectory(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        jobs = JobMarketService.open_listings()
        preferred = []
        own_profile = None
        if request.user.is_authenticated:
            own_profile = getattr(request.user, "customer_profile", None)
            worker = getattr(request.user, "worker_profile", None)
            if worker:
                preferred = list(worker.categories.values_list("id", flat=True))
            elif own_profile:
                preferred = list(JobListing.objects.filter(customer_profile=own_profile, is_direct=False)
                                 .order_by("-created_at").values_list("service_category_id", flat=True)[:5])
        if preferred:
            jobs = jobs.annotate(priority=Case(When(service_category_id__in=preferred, then=Value(0)),
                                               default=Value(1), output_field=IntegerField())).order_by("priority", "-created_at", "-id")
        else:
            jobs = jobs.order_by("-created_at", "-id")
        category = request.query_params.get("category")
        if category and category.isdecimal() and len(category) <= 12:
            jobs = jobs.filter(service_category_id=int(category))
        paginator = StandardResultsPagination()
        rows = paginator.paginate_queryset(jobs, request)
        response = paginator.get_paginated_response([{
            "id": job.pk, "title": job.title, "category": job.service_category.service_name,
            "budget": job.budget, "created_at": job.created_at,
            "can_open": bool((own_profile and job.customer_profile_id == own_profile.pk)
                             or (request.user.is_authenticated and getattr(request.user, "worker_profile", None)
                                 and job.service_category_id in preferred)),
        } for job in rows])
        response.data["categories"] = DirectoryCategorySerializer(DirectoryService.categories(), many=True).data
        winners = WorkerProfile.objects.filter(user__is_active=True, is_verified_worker=True, is_best_worker=True)
        response.data["best_workers"] = list(winners.order_by("-jobs_completed", "id").values(
            "id", "first_name", "last_name", "city", "jobs_completed")[:12])
        response["Cache-Control"] = "private, no-store"
        return response
