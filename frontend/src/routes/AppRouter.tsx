import React, { Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import {
  BarChart3,
  Bell,
  BookOpen,
  CalendarCheck,
  CalendarDays,
  ClipboardList,
  Code2,
  FileQuestion,
  FolderOpen,
  GraduationCap,
  LayoutDashboard,
  Trophy,
  User,
  Users
} from "lucide-react";
import { PublicLayout } from "../layouts/PublicLayout";
import { AnnouncementTicker } from "../components/AnnouncementTicker";
import { PortalLayout } from "../layouts/PortalLayout";
import { ProtectedRoute } from "../components/ProtectedRoute";
import { HomePage } from "../pages/HomePage";
import {
  AboutPage,
  AcademicsPage,
  ContactPage,
  EventsPage,
  FacultyPage,
  FacultyProfilePage,
  GalleryPage,
  LaboratoryDetailPage,
  LaboratoriesPage,
  PlacementsPage,
  ResearchPage,
  StudentActivitiesPage
} from "../pages/PublicPages";
import { LoginPage } from "../pages/LoginPage";
import { AdminSetupPage } from "../pages/AdminSetupPage";
import { NotFoundPage } from "../pages/NotFoundPage";
import { HodAndAdminOverview, StudentDashboardHome, StudentResultsView } from "../dashboard/Portals";
import { StudentAcademicResourcesPage, StudentCollegeExtrasView, StudentExtraModulesPage, StudentNotificationsPage, StudentProfilePage } from "../dashboard/StudentPortalPages";
import { PlacementPrepPage } from "../dashboard/PlacementPrepPage";
import { PeopleAndCmsPanel } from "../dashboard/AdminManagementPanels";
import { ContentAndQuestionBankPanel } from "../dashboard/AdminContentPanels";
import { YearMaterialsPanel } from "../dashboard/YearMaterialsPanel";
import { AttendanceReportsPanel, FacultyAttendanceMarker, StudentAttendanceView } from "../attendance/AttendanceManager";

const McqExamRunner = React.lazy(() =>
  import("../examinations/McqExamRunner").then((m) => ({ default: m.McqExamRunner }))
);
const CodingExamWorkspace = React.lazy(() =>
  import("../coding/CodingExamWorkspace").then((m) => ({ default: m.CodingExamWorkspace }))
);

const ExamWorkspaceFallback: React.FC = () => (
  <div className="flex min-h-[320px] items-center justify-center rounded-2xl border border-line bg-white p-8">
    <div className="text-center">
      <div className="mx-auto h-8 w-8 animate-spin rounded-full border-2 border-line border-t-royal" />
      <p className="mt-3 text-sm font-medium text-mutedtext">Loading examination workspace…</p>
    </div>
  </div>
);

const STUDENT_NAV = [
  { to: "/student", label: "Dashboard", icon: <LayoutDashboard className="h-4 w-4" /> },
  { to: "/student/profile", label: "My Profile", icon: <User className="h-4 w-4" /> },
  { to: "/student/attendance", label: "Attendance", icon: <CalendarCheck className="h-4 w-4" /> },
  { to: "/student/resources", label: "Study Materials", icon: <BookOpen className="h-4 w-4" /> },
  { to: "/student/placement-prep", label: "Placement Preparation", icon: <ClipboardList className="h-4 w-4" /> },
  { to: "/student/mcq-exams", label: "MCQ Examinations", icon: <FileQuestion className="h-4 w-4" /> },
  { to: "/student/coding-exams", label: "Coding Examinations", icon: <Code2 className="h-4 w-4" /> },
  { to: "/student/results", label: "Results & Analytics", icon: <BarChart3 className="h-4 w-4" /> },
  { to: "/student/timetable-fees", label: "Timetable, Results & Fees", icon: <CalendarDays className="h-4 w-4" /> },
  { to: "/student/campus-hub", label: "OD, Resume & Leaderboard", icon: <Trophy className="h-4 w-4" /> },
  { to: "/student/notifications", label: "Notifications", icon: <Bell className="h-4 w-4" /> }
];

const FACULTY_NAV = [
  { to: "/faculty-portal", label: "Mark Attendance", icon: <CalendarCheck className="h-4 w-4" /> },
  { to: "/faculty-portal/reports", label: "Attendance Reports", icon: <BarChart3 className="h-4 w-4" /> },
  { to: "/faculty-portal/year-materials", label: "Study Materials", icon: <BookOpen className="h-4 w-4" /> },
  { to: "/faculty-portal/content", label: "Question Bank & Content", icon: <FileQuestion className="h-4 w-4" /> },
  { to: "/faculty-portal/manage", label: "Documents, Exams & CMS", icon: <FolderOpen className="h-4 w-4" /> }
];

const HOD_ADMIN_NAV = [
  { to: "/admin", label: "Dashboard & Exams", icon: <LayoutDashboard className="h-4 w-4" /> },
  { to: "/admin/attendance", label: "Attendance & Reports", icon: <CalendarCheck className="h-4 w-4" /> },
  { to: "/admin/content", label: "Content & Question Bank", icon: <FileQuestion className="h-4 w-4" /> },
  { to: "/admin/year-materials", label: "Study Materials", icon: <BookOpen className="h-4 w-4" /> },
  { to: "/admin/manage", label: "Students, Faculty & CMS", icon: <Users className="h-4 w-4" /> }
];

const isStudentSubdomain =
  typeof window !== "undefined" && window.location.hostname.startsWith("students.");

export const AppRouter: React.FC = () => (
  <BrowserRouter>
    <div className="pb-10">
    <Routes>
      <Route element={<PublicLayout />}>
        <Route path="/" element={isStudentSubdomain ? <Navigate to="/student/login" replace /> : <HomePage />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="/academics" element={<AcademicsPage />} />
        <Route path="/faculty" element={<FacultyPage />} />
        <Route path="/faculty/:id" element={<FacultyProfilePage />} />
        <Route path="/laboratories" element={<LaboratoriesPage />} />
        <Route path="/laboratories/:slug" element={<LaboratoryDetailPage />} />
        <Route path="/research" element={<ResearchPage />} />
        <Route path="/student-activities" element={<StudentActivitiesPage />} />
        <Route path="/placements" element={<PlacementsPage />} />
        <Route path="/events" element={<EventsPage />} />
        <Route path="/gallery" element={<GalleryPage />} />
        <Route path="/contact" element={<ContactPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>

      <Route path="/students" element={<Navigate to="/student/login" replace />} />
      <Route path="/student/login" element={<LoginPage studentOnly />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/admin/setup" element={<AdminSetupPage />} />

      <Route
        path="/student"
        element={
          <ProtectedRoute allowedRoles={["STUDENT"]} loginPath="/student/login">
            <PortalLayout title="Student Portal" navItems={STUDENT_NAV} />
          </ProtectedRoute>
        }
      >
        <Route index element={<StudentDashboardHome />} />
        <Route path="profile" element={<StudentProfilePage />} />
        <Route path="attendance" element={<StudentAttendanceView />} />
        <Route path="resources" element={<YearMaterialsPanel />} />
        <Route path="placement-prep" element={<PlacementPrepPage />} />
        <Route path="mcq-exams" element={<Suspense fallback={<ExamWorkspaceFallback />}><McqExamRunner /></Suspense>} />
        <Route path="coding-exams" element={<Suspense fallback={<ExamWorkspaceFallback />}><CodingExamWorkspace /></Suspense>} />
        <Route path="results" element={<StudentResultsView />} />
        <Route path="timetable-fees" element={<StudentCollegeExtrasView />} />
        <Route path="campus-hub" element={<StudentExtraModulesPage />} />
        <Route path="notifications" element={<StudentNotificationsPage />} />
      </Route>


      <Route
        path="/faculty-portal"
        element={
          <ProtectedRoute allowedRoles={["FACULTY", "HOD", "SUPER_ADMIN"]}>
            <PortalLayout title="Faculty Portal" navItems={FACULTY_NAV} />
          </ProtectedRoute>
        }
      >
        <Route index element={<FacultyAttendanceMarker />} />
        <Route path="reports" element={<AttendanceReportsPanel />} />
        <Route path="year-materials" element={<YearMaterialsPanel />} />
        <Route path="content" element={<ContentAndQuestionBankPanel />} />
        <Route path="manage" element={<PeopleAndCmsPanel />} />
      </Route>

      <Route
        path="/hod"
        element={
          <ProtectedRoute allowedRoles={["HOD", "SUPER_ADMIN"]}>
            <PortalLayout title="HOD Dashboard" navItems={[{ to: "/hod", label: "Department Overview", icon: <LayoutDashboard className="h-4 w-4" /> }, { to: "/hod/attendance", label: "Attendance & Exports", icon: <CalendarCheck className="h-4 w-4" /> }, { to: "/hod/content", label: "Content & Question Bank", icon: <FileQuestion className="h-4 w-4" /> }, { to: "/hod/year-materials", label: "4-Year Timetables & Syllabi", icon: <GraduationCap className="h-4 w-4" /> }]} />
          </ProtectedRoute>
        }
      >
        <Route index element={<HodAndAdminOverview />} />
        <Route path="attendance" element={<AttendanceReportsPanel />} />
        <Route path="content" element={<ContentAndQuestionBankPanel />} />
        <Route path="year-materials" element={<YearMaterialsPanel />} />
      </Route>

      <Route
        path="/placement-coordinator"
        element={
          <ProtectedRoute allowedRoles={["PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN"]}>
            <PortalLayout title="Placement Coordinator" navItems={[{ to: "/placement-coordinator", label: "Placement Exams & Reports", icon: <BarChart3 className="h-4 w-4" /> }, { to: "/placement-coordinator/content", label: "Question Bank & Placement Data", icon: <FileQuestion className="h-4 w-4" /> }, { to: "/placement-coordinator/year-materials", label: "4-Year Timetables & Syllabi", icon: <GraduationCap className="h-4 w-4" /> }]} />
          </ProtectedRoute>
        }
      >
        <Route index element={<HodAndAdminOverview />} />
        <Route path="content" element={<ContentAndQuestionBankPanel />} />
        <Route path="year-materials" element={<YearMaterialsPanel />} />
      </Route>

      <Route
        path="/admin"
        element={
          <ProtectedRoute allowedRoles={["SUPER_ADMIN"]}>
            <PortalLayout title="Super Admin Panel" navItems={HOD_ADMIN_NAV} />
          </ProtectedRoute>
        }
      >
        <Route index element={<HodAndAdminOverview />} />
        <Route path="attendance" element={<AttendanceReportsPanel />} />
        <Route path="content" element={<ContentAndQuestionBankPanel />} />
        <Route path="year-materials" element={<YearMaterialsPanel />} />
        <Route path="manage" element={<PeopleAndCmsPanel />} />
      </Route>
    </Routes>
    </div>
    <AnnouncementTicker />
  </BrowserRouter>
);
