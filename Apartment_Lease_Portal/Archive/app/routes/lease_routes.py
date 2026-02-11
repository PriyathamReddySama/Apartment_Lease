from flask import render_template, request, redirect, url_for, session, flash, jsonify
from app import apartment
from app.models.tenants import Tenant
from app.models.apartments import Apartment
from app.models.applications import Application
from app.models.communities import Community
from app.models.managers import Manager
from app.models.lease_agreements import LeaseAgreement
from app.models.payments import Payment
from werkzeug.security import check_password_hash, generate_password_hash
from datetime import datetime, timedelta
from .decorators import login_required
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@apartment.route('/create_lease_agreement/<application_id>', methods=['GET', 'POST'])
@login_required
def create_lease_agreement(application_id):
    if session.get("user_type") != "tenant":
        flash("Unauthorized access.", "error")
        return redirect(url_for('tenant_login'))
    
    tenant_id = session.get("user_id")
    
    # Get application details
    application = Application.get_by_id(application_id)
    
    if not application or application.get('tenant_id') != tenant_id:
        flash("Application not found or unauthorized access.", "error")
        return redirect(url_for('view_tenant_applications'))
    
    # Check if application is approved
    if application.get('status') != 'approved':
        flash("You can only create a lease agreement for approved applications.", "error")
        return redirect(url_for('application_details', application_id=application_id))
    
    # Check if a lease agreement already exists for this application
    existing_lease = LeaseAgreement.collection.find_one({
        "application_id": application_id
    })
    
    if existing_lease:
        flash("A lease agreement already exists for this application.", "info")
        return redirect(url_for('view_lease_agreement', lease_id=existing_lease['_id']))
    
    # Get apartment details
    apartment = Apartment.get_by_id(application.get('apartment_id'))
    
    if not apartment:
        flash("Apartment information not found.", "error")
        return redirect(url_for('view_tenant_applications'))
    
    if request.method == 'POST':
        # Calculate lease end date based on start date and term
        start_date = datetime.strptime(request.form.get('start_date'), '%m-%d-%Y')
        lease_term = int(request.form.get('lease_term'))
        end_date = start_date + timedelta(days=lease_term * 30)  # Approximate months to days
        
        # Create lease agreement data
        lease_data = {
            "tenant_id": tenant_id,
            "apartment_id": application.get('apartment_id'),
            "application_id": application_id,
            "start_date": start_date,
            "end_date": end_date,
            "security_deposit": float(apartment.get('rent', 0) or 0),
            "monthly_rent": float(apartment.get('rent', 0) or 0),
            "lease_status": "pending",  # Will be set to active after payment
            "created_at": datetime.now(),
            "terms_accepted": True if request.form.get('terms_accepted') else False
        }
        
        # Create the lease agreement
        lease_id = LeaseAgreement.create(lease_data)
        
        flash("Lease agreement created successfully! Please proceed with the initial payment.", "success")
        return redirect(url_for('make_initial_payment', lease_id=lease_id))
    
    # Get community info
    community = None
    if apartment.get('community_id'):
        community = Community.get_by_id(apartment.get('community_id'))
    
    return render_template('tenant/create_lease_agreement.html',
                          application=application,
                          apartment=apartment,
                          community=community)

@apartment.route('/view_lease_agreement/<lease_id>')
@login_required
def view_lease_agreement(lease_id):
    if session.get("user_type") != "tenant":
        flash("Unauthorized access.", "error")
        return redirect(url_for('tenant_login'))
    
    tenant_id = session.get("user_id")
    
    # Get lease agreement details
    lease = LeaseAgreement.get_by_id(lease_id)
    
    if not lease or lease.get('tenant_id') != tenant_id:
        flash("Lease agreement not found or unauthorized access.", "error")
        return redirect(url_for('view_tenant_leases'))
    
    # Get apartment and application details
    apartment = Apartment.get_by_id(lease.get('apartment_id'))
    application = Application.get_by_id(lease.get('application_id'))
    
    # Get community info
    community = None
    if apartment and apartment.get('community_id'):
        community = Community.get_by_id(apartment.get('community_id'))
    
    # Get payment history for this lease
    payments = list(Payment.collection.find({"lease_id": lease_id}))
    
    return render_template('tenant/view_lease_agreement.html',
                          lease=lease,
                          apartment=apartment,
                          application=application,
                          community=community,
                          payments=payments)

@apartment.route('/view_tenant_leases')
@login_required
def view_tenant_leases():
    if session.get("user_type") != "tenant":
        flash("Unauthorized access.", "error")
        return redirect(url_for('tenant_login'))
    
    tenant_id = session.get("user_id")
    # Get all leases for this tenant using the model method
    leases = LeaseAgreement.get_by_tenant_id(tenant_id)
    # Attach related apartment and community info to each lease
    for lease in leases:
        apartment = Apartment.get_by_id(lease.get('apartment_id'))
        lease['apartment'] = apartment
        if apartment and apartment.get('community_id'):
            lease['community'] = Community.get_by_id(apartment.get('community_id'))
        else:
            lease['community'] = None
    from datetime import datetime
    return render_template('tenant/view_leases.html', leases=leases, now=datetime.now(), datetime=datetime)

@apartment.route('/make_initial_payment/<lease_id>', methods=['GET', 'POST'])
@login_required
def make_initial_payment(lease_id):
    if session.get("user_type") != "tenant":
        flash("Unauthorized access.", "error")
        return redirect(url_for('tenant_login'))
    
    tenant_id = session.get("user_id")
    
    # Get lease agreement details
    lease = LeaseAgreement.get_by_id(lease_id)
    
    if not lease or lease.get('tenant_id') != tenant_id:
        flash("Lease agreement not found or unauthorized access.", "error")
        return redirect(url_for('view_tenant_leases'))
    
    # Check if initial payment has already been made
    existing_payment = Payment.collection.find_one({
        "lease_id": lease_id,
        "payment_type": "initial"
    })
    
    if existing_payment:
        flash("Initial payment has already been made for this lease.", "info")
        return redirect(url_for('view_lease_agreement', lease_id=lease_id))
    
    # Get apartment details
    apartment = Apartment.get_by_id(lease.get('apartment_id'))
    
    if request.method == 'POST':
        # Calculate total amount (security deposit + first month's rent)
        total_amount = (lease.get('security_deposit') or 0) + (lease.get('monthly_rent') or 0)
        
        # Create payment data
        payment_data = {
            "lease_id": lease_id,
            "tenant_id": tenant_id,
            "total_amount": total_amount,
            "payment_method": request.form.get('payment_method'),
            "payment_type": "initial",  # To distinguish from regular rent payments
            "payment_status": "completed",
            "transaction_id": f"INIT-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "timestamp": datetime.now()
        }
        
        # Create the payment record
        Payment.create(payment_data)
        
        # Update lease status to active
        LeaseAgreement.update(lease_id, {
            "lease_status": "active",
            "payment_completed": True
        })
        
        # Update apartment status to occupied
        Apartment.update(lease.get('apartment_id'), {
            "status": "occupied"
        })
        
        flash("Initial payment completed successfully! Your lease is now active.", "success")
        return redirect(url_for('view_lease_agreement', lease_id=lease_id))
    
    # Calculate total amount due
    total_due = (lease.get('security_deposit') or 0) + (lease.get('monthly_rent') or 0)
    
    return render_template('tenant/make_initial_payment.html',
                          lease=lease,
                          apartment=apartment,
                          total_due=total_due)

@apartment.route('/make_rent_payment/<lease_id>', methods=['GET', 'POST'])
@login_required
def make_rent_payment(lease_id):
    if session.get("user_type") != "tenant":
        flash("Unauthorized access.", "error")
        return redirect(url_for('tenant_login'))
    
    tenant_id = session.get("user_id")
    
    # Get lease agreement details
    lease = LeaseAgreement.get_by_id(lease_id)
    
    if not lease or lease.get('tenant_id') != tenant_id:
        flash("Lease agreement not found or unauthorized access.", "error")
        return redirect(url_for('view_tenant_leases'))
    
    # Check if lease is active
    if lease.get('lease_status') != 'active':
        flash("You can only make payments for active leases.", "error")
        return redirect(url_for('view_lease_agreement', lease_id=lease_id))
    
    # Get apartment details
    apartment = Apartment.get_by_id(lease.get('apartment_id'))
    
    if request.method == 'POST':
        # Safely get amount from form, default to 0 if missing
        amount_str = request.form.get('amount')
        try:
            amount = float(amount_str)
        except (TypeError, ValueError):
            amount = 0.0
        # Safely get due_date from form, default to now if missing
        due_date_str = request.form.get('due_date')
        if due_date_str:
            due_date = datetime.strptime(due_date_str, '%m-%d-%Y')
        else:
            due_date = datetime.now()
        # Create payment data
        payment_data = {
            "lease_id": lease_id,
            "tenant_id": tenant_id,
            "total_amount": amount,
            "payment_method": request.form.get('payment_method'),
            "payment_type": "rent",
            "payment_status": "completed",
            "transaction_id": f"RENT-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "due_date": due_date,
            "timestamp": datetime.now()
        }
        # Create the payment record
        Payment.create(payment_data)
        flash("Rent payment completed successfully!", "success")
        return redirect(url_for('view_lease_agreement', lease_id=lease_id))
    
    return render_template('tenant/make_rent_payment.html',
                          lease=lease,
                          apartment=apartment)
