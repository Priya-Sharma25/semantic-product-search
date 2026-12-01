import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import About from "./pages/About.jsx";
import Compare from "./pages/Compare.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Explorer from "./pages/Explorer.jsx";
import Home from "./pages/Home.jsx";
import Login from "./pages/Login.jsx";
import Me from "./pages/Me.jsx";
import NotFound from "./pages/NotFound.jsx";
import Product from "./pages/Product.jsx";
import Results from "./pages/Results.jsx";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="search" element={<Results />} />
        <Route path="product/:asin" element={<Product />} />
        <Route path="compare" element={<Compare />} />
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="explore" element={<Explorer />} />
        <Route path="me" element={<Me />} />
        <Route path="login" element={<Login />} />
        <Route path="about" element={<About />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
