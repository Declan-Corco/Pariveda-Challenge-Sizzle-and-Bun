# Sizzle & Bun

Thank you for looking at my project Sizzle and Bun, I spent a lot of time on it so I hope you enjoy! (Before playing
the game make sure you run the [ENV Variable exe](https://github.com/Declan-Corco/Pariveda-Challenge-Sizzle-and-Bun/releases/latest)!)

This project is meant to be a kiosk / app for a hypothetical restaurant called Sizzle & Bun. I was inspired to make
this by several fast food restaurant apps that allow you to get discounts as a reward for completing games within the
app.

So to go about this, I created a 3D user interface that allows users to login with an actual account (all hosted on my
own personal server), choose between 3 games to play, and use the discounts won from those games to buy from a menu.

**Go to [Releases](https://github.com/Declan-Corco/Pariveda-Challenge-Sizzle-and-Bun/releases/latest) to download the
full project.**

## Contents

- [Programming Process](#programming-process)
- [Asset Creation](#asset-creation)
- [Server Setup](#server-setup)
- [AI Usage](#ai-usage)

## Programming Process

As you can probably tell by looking at the source code, this project was written with Python, which is not usually the
program of choice for writing games, let alone games in the third dimension. When I had this idea, I initially
researched the existing options for 3D engines built for Python, and they were not impressive. The only one that seemed
viable at first was an engine called Panda3D, and it was less than ideal for my use case.

Panda3D uses Standard Shadow Mapping instead of the more commonly seen Cascade Shadow Mapping, meaning only an extremely
limited area of the 3D space could be affected by shadows, and at a very low resolution. So instead, I took it upon
myself to create my own system for 3D rendering in Python. I used the library ModernGL, which exposes the standard
OpenGL bindings to Python, and another one called PyGame, which allows for simple window creation and input detection.

This engine loads .glb models and their textures, which meant I was able to use models I created in Blender within the
game with relative ease. The engine also handles complex systems like sound and physics.

I also decided to build the programs in this project into EXE files using the Nuitka library, allowing for easy
distribution and safety of the project.

## Asset Creation

As far as creative software I used in this project, I used Blender for 3D model creation, as well as Photoshop for
texture creation. All sound effects I used in this project were free licensed and from the internet.

## Server Setup

The most advanced section of this project was how I integrated my own personal server into it. I have a Dell Optiplex
at my home in Tennessee running Linux, which I have been able to remote into and use as a personal server. I thought
that the best way to sell the idea of this project is to make proper account handling and data saving! So I set up
this server with a Cloudflare tunnel, and allowed the Python program to interact with it using the requests library.

This server setup allows account creation through both standard email addresses (with 2-step verification) as well as
a sign in with Google option, which I set up using Google's OAuth API, which required me to create verifiable branding
for the app. All of the discounts the user earns are saved to and loaded from the server, allowing saving of progress
even after the game is closed.

## AI Usage

Finally, as required, I will report my AI usage in the project. Where AI helped the most was with helping create the
engine, particularly with complex concepts like Perspective Math, Shading, and Collisions. Those complex topics
required me to use AI to gain further understanding of them. However, as far as the rest of the Frontend goes, I
created the 3D assets seen within the project, as well as designed the UI.

One other aspect I used AI with was to ensure the safety of the server itself. I have already used the requests library
in other projects, but never to run on my own server. I used AI to ensure that my uses of the requests library were
safe and proper.

---

As far as integrating what I've learned from this class, I've used file reading and writing with delimits and OOP, as
well as expanded my Python knowledge by learning 3D aspects, input gathering, as well as game design. I hope you enjoy
this project as much as I did making it!
