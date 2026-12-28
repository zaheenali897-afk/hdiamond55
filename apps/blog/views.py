from django.shortcuts import get_object_or_404
from django.views.generic import DetailView, ListView

from apps.dashboard.owner import can_use_admin
from apps.dashboard.permissions import has
from .models import Post


class PostListView(ListView):
    template_name = "blog/list.html"
    context_object_name = "posts"
    paginate_by = 9

    def get_queryset(self):
        return Post.objects.published()


class PostDetailView(DetailView):
    template_name = "blog/detail.html"
    context_object_name = "post"

    def get_object(self, queryset=None):
        drafts = can_use_admin(self.request.user) and has(self.request.user, "blog.view_post")
        qs = Post.objects.all() if drafts else Post.objects.published()
        return get_object_or_404(qs, slug=self.kwargs["slug"])

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["more_posts"] = Post.objects.published().exclude(pk=self.object.pk)[:3]
        return ctx
