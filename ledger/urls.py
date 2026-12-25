from django.urls import path

from . import views

app_name = "ledger"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("login/", views.login_view, name="login"),
    path("signup/", views.signup_view, name="signup"),
    path("logout/", views.logout_view, name="logout"),
    path("demo/", views.demo_login_view, name="demo_login"),
    path("expense/add/", views.add_expense, name="add_expense"),
    path("iou/add/", views.add_iou, name="add_iou"),
    path("split/add/", views.add_split, name="add_split"),
    path("settlement/add/", views.add_settlement, name="add_settlement"),
    path("budget/set/", views.set_budget, name="set_budget"),
    path("transaction/<int:tx_id>/delete/", views.delete_transaction, name="delete_transaction"),
]