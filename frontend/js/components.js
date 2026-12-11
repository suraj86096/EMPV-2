// Small presentational Vue components. The parent app owns state and actions.
const appComponents = {
  topNav: {
    props: ["app"],
    template: `<nav class="navbar navbar-expand-lg navbar-dark bg-navy px-3">
      <a class="navbar-brand fw-bold" href="#">EMP<span class="brand-dot">.</span></a>
      <span class="text-white-50 small ms-2">Examination Management Portal</span>
      <div v-if="app.user" class="ms-auto d-flex align-items-center gap-3">
        <span class="text-white small">{{ app.user.name }} · {{ app.user.role }}</span>
        <button class="btn btn-sm btn-outline-light" @click="app.logout">Sign out</button>
      </div>
    </nav>`
  },
  authPanel: {
    props: ["app"],
    template: `<div class="auth-wrap">
      <section class="auth-art"><span class="eyebrow">CAMPUS ASSESSMENTS</span>
        <h1>Every examination,<br>in its right place.</h1>
        <p>One clear workspace for scheduling, booking and evaluation.</p><div class="art-mark">E</div>
      </section>
      <section class="auth-card">
        <template v-if="!app.registering"><h2>Welcome back</h2><p class="muted">Choose your account type to continue</p></template>
        <template v-else><h2>Create student account</h2><p class="muted">Only students can self-register</p></template>
        <div v-if="app.error" class="alert alert-danger py-2">{{ app.error }}</div>
        <div v-if="app.success" class="alert alert-success py-2">{{ app.success }}</div>
        <div v-if="!app.registering" class="role-picker mb-3" role="group" aria-label="Choose account type">
          <button v-for="role in ['student','examiner','admin']" :key="role" type="button" class="role-choice" :class="{active:app.loginRole===role}" @click="app.loginRole=role">{{ role }}</button>
        </div>
        <div v-if="!app.registering" class="role-hint mb-3">
          <template v-if="app.loginRole==='student'">Students: sign in with your registered email and password. New students can create an account below.</template>
          <template v-else-if="app.loginRole==='examiner'">Examiners: sign in with the account and temporary password provided by your Admin. Examiner registration is not open.</template>
          <template v-else>Admin: sign in with the pre-created administrator account.</template>
        </div>
        <div v-if="app.registering" class="mb-3"><label class="form-label" for="register-name">Full name</label><input id="register-name" name="name" autocomplete="name" class="form-control" v-model="app.form.full_name"></div>
        <div class="mb-3"><label class="form-label" for="auth-email">Email address</label><input id="auth-email" name="email" autocomplete="email" class="form-control" type="email" v-model="app.form.email"></div>
        <div class="mb-3"><label class="form-label" for="auth-password">Password</label><input id="auth-password" name="password" :autocomplete="app.registering ? 'new-password' : 'current-password'" class="form-control" type="password" v-model="app.form.password" @keyup.enter="app.submitAuth"></div>
        <div v-if="app.registering" class="mb-3"><label class="form-label" for="register-department">Department</label><input id="register-department" name="organization" autocomplete="organization" class="form-control" v-model="app.form.department"></div>
        <button class="btn btn-primary w-100 py-2 mt-2" @click="app.submitAuth" :disabled="app.busy">{{ app.busy ? 'Please wait…' : (app.registering ? 'Create account' : 'Sign in') }}</button>
        <button class="btn btn-link w-100 mt-2" @click="app.registering=!app.registering; app.loginRole='student'; app.error=''; app.success=''">{{ app.registering ? 'Already have an account? Sign in' : 'New student? Create an account' }}</button>
        <div class="small text-center text-secondary mt-2">Admin demo: admin@emp.com · Admin@123</div>
      </section>
    </div>`
  },
  sideNav: {
    props: ["app"],
    template: `<aside class="col-12 col-lg-2"><div class="sidebar card border-0">
      <div class="small text-uppercase text-secondary fw-semibold px-3 pt-3">Workspace</div>
      <button v-for="item in app.menu" :key="item" class="nav-item" :class="{active:app.view===item}" @click="app.open(item)">
        <span class="nav-glyph">{{ app.glyph(item) }}</span>{{ item }}
      </button>
    </div></aside>`
  },
  recordEditor: {
    props: ["app"],
    template: `<div v-if="app.formOpen" class="card clean-card p-4 mb-4">
      <div class="d-flex justify-content-between"><h5>{{ app.createLabel }}</h5><button class="btn-close" @click="app.formOpen=false"></button></div>
      <div class="row g-3">
        <div class="col-md-6" v-for="field in app.formFields" :key="field.key" v-show="!field.adminOnly||app.user.role==='admin'">
          <label class="form-label">{{ field.label }}</label>
          <select v-if="field.options" class="form-select" v-model="app.record[field.key]"><option value="">Select {{ field.label }}</option><option v-for="opt in field.options" :key="opt.value" :value="opt.value">{{ opt.label }}</option></select>
          <textarea v-else-if="field.type==='textarea'" class="form-control" v-model="app.record[field.key]" rows="2"></textarea>
          <input v-else class="form-control" :type="field.type||'text'" v-model="app.record[field.key]" :disabled="app.editingId&&field.key==='course_code'" :placeholder="field.placeholder||''">
        </div>
      </div>
      <div class="mt-3"><button class="btn btn-primary" @click="app.saveRecord">Save</button><button class="btn btn-light ms-2" @click="app.formOpen=false">Cancel</button></div>
    </div>`
  },
  evaluationForm: {
    props: ["app"],
    template: `<div v-if="app.evaluationOpen" class="card clean-card p-4 mb-4">
      <div class="d-flex justify-content-between"><h5>Evaluate {{ app.evaluationBooking?.student_name }}</h5><button class="btn-close" @click="app.evaluationOpen=false"></button></div>
      <div class="row g-3 mt-1">
        <div class="col-md-6" v-for="criterion in app.evaluationCriteria" :key="criterion.id"><label class="form-label">{{ criterion.criterion_name }} <span class="text-secondary">/ {{ criterion.maximum_marks }}</span></label><input class="form-control" type="number" min="0" :max="criterion.maximum_marks" step="0.5" v-model="app.evaluationMarks[criterion.id]"></div>
        <div class="col-12"><label class="form-label">Remarks</label><textarea class="form-control" v-model="app.evaluationRemarks" rows="2"></textarea></div>
      </div>
      <button class="btn btn-primary mt-3" @click="app.submitEvaluation">Submit evaluation</button>
    </div>`
  },
  overviewPanel: {
    props: ["app"],
    template: `<div v-if="app.view==='Overview'">
      <div class="dashboard-intro mb-3"><div><h2 class="h4 mb-1">{{ app.dashboardTitle }}</h2><p class="muted mb-0">{{ app.dashboardSubtitle }}</p></div><span class="status-pill">{{ app.user.role }} account</span></div>
      <div class="row g-3 mb-4"><div class="col-6 col-md-4 col-xl-3" v-for="(value,key) in app.stats" :key="key"><div class="stat-card"><span>{{ app.pretty(key) }}</span><strong>{{ value }}</strong></div></div></div>
      <div v-if="app.user.role==='admin'" class="row g-3 mb-4">
        <section class="col-md-6 col-xl-4" v-for="item in app.dashboardLinks" :key="item.title"><button class="quick-card w-100 text-start" @click="app.open(item.view)"><span class="quick-icon">{{item.icon}}</span><span><strong>{{item.title}}</strong><small>{{item.description}}</small></span><span class="quick-arrow">›</span></button></section>
      </div>
      <div v-if="app.user.role==='examiner'" class="row g-3 mb-4">
        <section class="col-md-6"><div class="card clean-card h-100"><div class="card-header bg-white fw-semibold">Examiner workspace</div><div class="p-3 d-grid gap-2"><button class="quick-card" @click="app.open('Examinations')"><span class="quick-icon">E</span><span><strong>Assigned examinations</strong><small>View exams and mark them complete</small></span><span class="quick-arrow">›</span></button><button class="quick-card" @click="app.open('Slots')"><span class="quick-icon">S</span><span><strong>Manage your slots</strong><small>Create and update available times</small></span><span class="quick-arrow">›</span></button><button class="quick-card" @click="app.open('Bookings')"><span class="quick-icon">B</span><span><strong>Booked students</strong><small>Review bookings and start evaluations</small></span><span class="quick-arrow">›</span></button></div></div></section>
        <section class="col-md-6"><div class="card clean-card h-100 p-4 examiner-tip"><span class="eyebrow">YOUR NEXT STEP</span><h3 class="h5 mt-2">Keep evaluations moving</h3><p class="muted mb-3">Open your bookings to evaluate students with the examination rubric. Once all bookings are handled, mark the examination complete.</p><button class="btn btn-primary align-self-start" @click="app.open('Bookings')">Open bookings</button></div></section>
      </div>
      <div v-if="app.user.role==='student'" class="row g-3 mb-4">
        <section class="col-xl-6"><div class="card clean-card h-100"><div class="card-header bg-white fw-semibold">Available examinations</div><div class="list-group list-group-flush"><div v-for="exam in app.dashboardDetails.available_examinations" :key="exam.id" class="list-group-item d-flex justify-content-between"><span>{{ exam.exam_name }} <small class="text-secondary">· {{ exam.course_name }}</small></span><span class="badge bg-light text-dark">{{ exam.status }}</span></div><div v-if="!app.dashboardDetails.available_examinations?.length" class="list-group-item text-secondary">No examinations currently available.</div></div><button class="btn btn-link text-start" @click="app.open('Examinations')">Browse examinations</button></div></section>
        <section class="col-xl-6"><div class="card clean-card h-100"><div class="card-header bg-white fw-semibold">Available slots</div><div class="list-group list-group-flush"><div v-for="slot in app.dashboardDetails.available_slots" :key="slot.id" class="list-group-item d-flex justify-content-between align-items-center"><span>{{ slot.exam_name }} · {{ slot.exam_date }} {{ slot.start_time }} <small class="d-block text-secondary">{{ slot.examiner_name }} · {{ slot.available_seats }} seat(s)</small></span><button class="btn btn-sm btn-primary" @click="app.book(slot.id)">Book</button></div><div v-if="!app.dashboardDetails.available_slots?.length" class="list-group-item text-secondary">No bookable slots in the current booking windows.</div></div><button class="btn btn-link text-start" @click="app.open('Slots')">View all slots</button></div></section>
        <section class="col-xl-6"><div class="card clean-card h-100"><div class="card-header bg-white fw-semibold">Upcoming examinations</div><div class="list-group list-group-flush"><div v-for="exam in app.dashboardDetails.upcoming_examinations" :key="exam.booking_id" class="list-group-item">{{ exam.exam_name }} · {{ exam.exam_date }} {{ exam.start_time }}<small class="d-block text-secondary">{{ exam.examiner_name }} · {{ exam.course_name }}</small></div><div v-if="!app.dashboardDetails.upcoming_examinations?.length" class="list-group-item text-secondary">No upcoming bookings.</div></div></div></section>
        <section class="col-xl-6"><div class="card clean-card h-100"><div class="card-header bg-white fw-semibold">Booked examination slots</div><div class="list-group list-group-flush"><div v-for="booking in app.dashboardDetails.booked_slots" :key="booking.booking_id" class="list-group-item">{{ booking.exam_name }} · {{ booking.exam_date }} {{ booking.start_time }}<small class="d-block text-secondary">{{ booking.examiner_name }} · {{ booking.status }}</small></div><div v-if="!app.dashboardDetails.booked_slots?.length" class="list-group-item text-secondary">No active bookings.</div></div><button class="btn btn-link text-start" @click="app.open('History')">View booking history</button></div></section>
        <section class="col-xl-6"><div class="card clean-card h-100"><div class="card-header bg-white fw-semibold">Published results</div><div class="list-group list-group-flush"><div v-for="result in app.dashboardDetails.published_results" :key="result.exam_name+result.exam_date" class="list-group-item">{{ result.exam_name }} · {{ result.total_marks }}/{{ result.maximum_marks }}<small class="d-block text-secondary">{{ result.exam_date }} · {{ result.remarks || 'No feedback provided' }}</small></div><div v-if="!app.dashboardDetails.published_results?.length" class="list-group-item text-secondary">No published results yet.</div></div><button class="btn btn-link text-start" @click="app.open('Results')">View results</button></div></section>
      </div>
    </div>`
  },
  dataTable: {
    props: ["app"],
    template: `<div v-if="app.view!=='Profile'" class="card clean-card">
      <div class="card-header bg-white border-0 p-3 d-flex flex-wrap gap-2 align-items-center">
        <h5 class="mb-0 me-auto">{{ app.view }} list</h5>
        <input v-model="app.search" class="form-control form-control-sm search-box" placeholder="Search records…">
        <template v-if="app.view==='Examinations'">
          <select v-model="app.examFilters.course_id" class="form-select form-select-sm search-box"><option value="">All courses</option><option v-for="course in app.dropdowns.courses" :key="course.id" :value="String(course.id)">{{ course.course_code }} · {{ course.course_name }}</option></select>
          <select v-model="app.examFilters.exam_type" class="form-select form-select-sm search-box"><option value="">All types</option><option>Viva</option><option>Practical</option><option>Project Demo</option><option>Assessment</option></select>
          <select v-model="app.examFilters.status" class="form-select form-select-sm search-box"><option value="">All statuses</option><option>Draft</option><option>Slot Creation</option><option>Booking Open</option><option>Closed</option><option>Completed</option></select>
        </template>
        <button v-if="app.user.role==='student' && app.view==='History'" class="btn btn-sm btn-outline-primary" @click="app.requestExport">Export CSV</button>
        <button v-if="app.user.role==='admin' && app.view==='Examinations'" class="btn btn-sm btn-outline-success" @click="app.publishExam">Publish results</button>
      </div>
      <div class="table-responsive"><table class="table align-middle mb-0">
        <thead><tr><th v-for="col in app.columns" :key="col.key">{{ col.label }}</th>
          <th v-if="(app.view==='Slots' && app.user.role==='student') || ((app.view==='Bookings'||app.view==='Evaluations') && ['student','examiner','admin'].includes(app.user.role)) || (app.view==='Examinations'&&app.user.role==='examiner') || (app.user.role==='admin'&&['Courses','Examinations','Rubrics','Examiners','Students','Assignments'].includes(app.view)) || (app.view==='Slots'&&['examiner','admin'].includes(app.user.role))">Action</th>
          <th v-if="app.user.role==='admin'&&app.view==='Examinations'">Windows</th>
        </tr></thead>
        <tbody><tr v-for="(row,i) in app.filteredRows" :key="row.id||i">
          <td v-for="col in app.columns" :key="col.key">{{ row[col.key] ?? '—' }}</td>
          <td v-if="app.view==='Slots' && app.user.role==='student'"><button class="btn btn-sm btn-primary" @click="app.book(row.id)">Book slot</button></td>
          <td v-if="app.view==='Slots' && ['examiner','admin'].includes(app.user.role)"><button class="btn btn-sm btn-outline-primary" @click="app.editRecord(row)">Edit</button><button class="btn btn-sm btn-outline-danger ms-1" @click="app.deleteRecord(row)">Remove</button></td>
          <td v-if="app.view==='Examinations'&&app.user.role==='examiner'"><button v-if="row.status!=='Completed'" class="btn btn-sm btn-outline-success" @click="app.completeExam(row)">Mark complete</button></td>
          <td v-if="app.view==='Bookings' && app.user.role==='student'"><button v-if="row.status==='Booked'" class="btn btn-sm btn-outline-danger" @click="app.cancel(row.id)">Cancel</button></td>
          <td v-if="(app.view==='Bookings'||app.view==='Evaluations') && app.user.role==='examiner'"><button v-if="row.status==='Booked'" class="btn btn-sm btn-outline-primary" @click="app.startEvaluation(row)">Evaluate</button></td>
          <td v-if="app.view==='Bookings' && app.user.role==='admin'"><button v-if="row.status==='Booked'" class="btn btn-sm btn-outline-primary" @click="app.reschedule(row)">Reschedule</button></td>
          <td v-if="app.user.role==='admin'&&['Courses','Examinations','Rubrics','Examiners','Students','Assignments'].includes(app.view)">
            <button v-if="app.view!=='Assignments'" class="btn btn-sm btn-outline-primary" @click="app.editRecord(row)">Edit</button>
            <button v-if="['Courses','Examinations','Rubrics','Examiners'].includes(app.view)" class="btn btn-sm btn-outline-danger ms-1" @click="app.deleteRecord(row)">Delete</button>
            <button v-if="app.view==='Students'" class="btn btn-sm btn-outline-warning ms-1" @click="app.setAccountActive(row)">{{ row.is_active?'Disable':'Enable' }}</button>
            <button v-if="app.view==='Assignments'" class="btn btn-sm btn-outline-danger ms-1" @click="app.unassignExaminer(row)">Unassign</button>
          </td>
          <td v-if="app.user.role==='admin'&&app.view==='Examinations'"><button class="btn btn-sm btn-outline-secondary" @click="app.toggleWindow(row,'slot_creation_open')">{{ row.slot_creation_open?'Close slot creation':'Open slot creation' }}</button><button class="btn btn-sm btn-outline-secondary ms-1" @click="app.toggleWindow(row,'booking_open')">{{ row.booking_open?'Close booking':'Open booking' }}</button></td>
        </tr>
        <tr v-if="!app.filteredRows.length"><td :colspan="app.columns.length+2" class="empty-cell">No records found. Try another section or search.</td></tr>
        </tbody>
      </table></div>
    </div>`
  }
};
